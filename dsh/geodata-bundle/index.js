/**
 * GeoDatasSkills Host bundle for DeepSeek Harness.
 *
 * Exposes bounded, deterministic GeoDatasSkills CLI workflows to the agent:
 * inspect -> plan -> apply -> validate, plus deterministic multi-source batch preflight.
 * The model proposes rules; the Python engine performs every conversion.
 */

import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const execFileAsync = promisify(execFile);

export const inject = ['tools'];

const BUNDLE_DIR = path.dirname(fileURLToPath(import.meta.url));
const LINKED_REPO_ROOT = path.resolve(BUNDLE_DIR, '..', '..');

function params(properties, required = []) {
  return { type: 'object', properties, required, additionalProperties: false };
}

function textOutput(maxChars = 14000) {
  return {
    schema: {},
    render(_args, value) {
      let text = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
      if (text === undefined) text = '';
      if (text.length > maxChars) {
        text = `${text.slice(0, maxChars)}\n… truncated (${text.length - maxChars} chars omitted)`;
      }
      return [{ type: 'text', text }];
    },
  };
}

function parseJsonOutput(text) {
  const trimmed = String(text ?? '').trim();
  if (!trimmed) return null;
  try {
    return JSON.parse(trimmed);
  } catch {
    return null;
  }
}

function bufferToText(value) {
  if (Buffer.isBuffer(value)) return value.toString('utf8');
  return value == null ? '' : String(value);
}

export function apply(ctx, rawConfig = {}) {
  const python = String(rawConfig.python || process.env.GEODATA_PYTHON || 'python');
  const pythonArgs = Array.isArray(rawConfig.pythonArgs) ? rawConfig.pythonArgs.map(String) : [];
  const defaultTimeout = Number(rawConfig.timeoutMs) > 0 ? Number(rawConfig.timeoutMs) : 120000;
  const applyTimeout = Number(rawConfig.applyTimeoutMs) > 0
    ? Number(rawConfig.applyTimeoutMs)
    : Math.max(defaultTimeout, 600000);
  const configuredRoot = rawConfig.workspaceRoot || process.env.GEODATA_WORKSPACE;
  const workspaceRoot = configuredRoot
    ? path.resolve(String(configuredRoot))
    : existsSync(path.join(LINKED_REPO_ROOT, 'src', 'geodataskills'))
      ? LINKED_REPO_ROOT
      : process.cwd();

  async function runCli(args, exec, { timeoutMs = defaultTimeout } = {}) {
    try {
      const { stdout } = await execFileAsync(python, [...pythonArgs, '-m', 'geodataskills', ...args], {
        cwd: workspaceRoot,
        env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
        timeout: timeoutMs,
        maxBuffer: 16 * 1024 * 1024,
        windowsHide: true,
        signal: exec?.signal,
      });
      const parsed = parseJsonOutput(stdout);
      return parsed === null ? { output: String(stdout).slice(0, 12000) } : parsed;
    } catch (error) {
      const stdout = bufferToText(error.stdout);
      const stderr = bufferToText(error.stderr);
      const parsed = parseJsonOutput(stdout);
      if (parsed && typeof parsed === 'object') {
        // e.g. validate returns valid:false with exit code 1: still a structured result.
        return { ...parsed, exitCode: typeof error.code === 'number' ? error.code : 1 };
      }
      if (error.name === 'AbortError') throw new Error('geodataskills command aborted');
      const tail = (stderr || stdout || error.message || '').trim().split(/\r?\n/).slice(-12).join('\n');
      throw new Error(`geodataskills ${args[0] || ''} failed (exit ${error.code ?? '?'}): ${tail || error.message}`);
    }
  }

  async function withTempRules(rules, run) {
    if (rules === undefined || rules === null) return run(undefined);
    if (typeof rules !== 'object' || Array.isArray(rules)) throw new Error('rules must be a JSON object');
    const dir = await mkdtemp(path.join(os.tmpdir(), 'geodata-dsh-'));
    const file = path.join(dir, 'rules.json');
    try {
      await writeFile(file, JSON.stringify(rules, null, 2), 'utf8');
      return await run(file);
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  }

  function registerTool(definition) {
    if (typeof ctx.effect === 'function') {
      ctx.effect(() => ctx.tools.register(definition));
    } else {
      ctx.tools.register(definition);
    }
  }

  registerTool({
    name: 'geodata_inspect',
    description: 'Inspect one GeoDatasSkills source: returns source_type, schema profile, inferred field mapping with confidence/evidence, bounded sample rows and warnings. Read-only; call before geodata_plan. Deep conversion supports CSV/TSV/JSON/GeoJSON/WKT/GPX/trajectory, GeoPackage, GeoTIFF (needs rasterio), LAS/LAZ point clouds (laspy+lazrs), Shapefile (pyshp) and KML/KMZ; CityJSON/3D Tiles/glTF remain metadata-only. Relative paths resolve from the GeoDatasSkills root (or configured workspaceRoot).',
    parameters: params({
      source: { type: 'string', description: 'Source file path (absolute, or relative to the GeoDatasSkills root/workspaceRoot).' },
      coordinateSystem: { type: 'string', description: 'Source CRS label, e.g. EPSG:4326. Label/projection handled by the engine; confirm with the user.' },
      sample: { type: 'integer', description: 'Number of sample rows to include (default 3). Keep small.' },
    }, ['source']),
    output: textOutput(),
    isConcurrencySafe: () => true,
    async execute(args, exec) {
      const cliArgs = ['inspect', String(args.source)];
      if (args.coordinateSystem) cliArgs.push('--coordinate-system', String(args.coordinateSystem));
      if (Number.isInteger(args.sample)) cliArgs.push('--sample', String(args.sample));
      return runCli(cliArgs, exec);
    },
  });

  registerTool({
    name: 'geodata_plan',
    description: 'Propose a reviewable GeoDatasSkills RuleProfile draft for one source: per-role field mapping with confidence and evidence, needs_confirmation items, warnings and draft_rules. Does not write data. Review needs_confirmation with the user before geodata_apply; low-confidence or missing CRS must be confirmed rather than guessed.',
    parameters: params({
      source: { type: 'string', description: 'Source file path.' },
      rules: { type: 'object', additionalProperties: true, description: 'Optional base RuleProfile JSON to merge with inferred fields.' },
      coordinateSystem: { type: 'string', description: 'Source CRS label, e.g. EPSG:4326.' },
      sample: { type: 'integer', description: 'Sample rows to include (default 3).' },
    }, ['source']),
    output: textOutput(18000),
    isConcurrencySafe: () => true,
    async execute(args, exec) {
      return withTempRules(args.rules, async (rulesFile) => {
        const cliArgs = ['plan', String(args.source)];
        if (rulesFile) cliArgs.push('--rules', rulesFile);
        if (args.coordinateSystem) cliArgs.push('--coordinate-system', String(args.coordinateSystem));
        if (Number.isInteger(args.sample)) cliArgs.push('--sample', String(args.sample));
        return runCli(cliArgs, exec);
      });
    },
  });

  registerTool({
    name: 'geodata_apply',
    description: 'Run deterministic ingestion for one source into an artifact directory (dataset.json, rules.json, manifest.json, report.html). Writes files. Only call after reviewing geodata_plan and confirming needs_confirmation items with the user. Never hand-edit the exported dataset: change rules and re-apply. Returns a compact summary (paths + counts).',
    parameters: params({
      source: { type: 'string', description: 'Source file path.' },
      outDir: { type: 'string', description: 'Output job directory (absolute, or relative to the GeoDatasSkills root).' },
      rules: { type: 'object', additionalProperties: true, description: 'Complete RuleProfile JSON (e.g. the reviewed draft_rules, possibly modified).' },
      coordinateSystem: { type: 'string', description: 'Source CRS label applied to output metadata.' },
      datasetId: { type: 'string', description: 'Stable dataset id used in dataset.json and manifest.json.' },
      outputMode: { type: 'string', enum: ['compact', 'standard', 'full', 'debug'], description: 'Output projection mode (default standard).' },
      html: { type: 'boolean', description: 'Write report.html (default true).' },
    }, ['source', 'outDir']),
    output: textOutput(8000),
    isConcurrencySafe: () => false,
    async execute(args, exec) {
      return withTempRules(args.rules, async (rulesFile) => {
        const cliArgs = ['apply', String(args.source), '--out-dir', String(args.outDir)];
        if (rulesFile) cliArgs.push('--rules', rulesFile);
        if (args.coordinateSystem) cliArgs.push('--coordinate-system', String(args.coordinateSystem));
        if (args.datasetId) cliArgs.push('--dataset-id', String(args.datasetId));
        if (args.outputMode) cliArgs.push('--output-mode', String(args.outputMode));
        if (args.html === false) cliArgs.push('--no-html');
        return runCli(cliArgs, exec, { timeoutMs: applyTimeout });
      });
    },
  });

  registerTool({
    name: 'geodata_validate',
    description: 'Validate a GeoDatasSkills dataset export (structure + statistics consistency + JSON Schema when jsonschema is installed) and optionally verify its manifest content hash. Read-only. Returns {valid, errors, warnings, object_count, invalid_count} plus manifest verification when provided. valid:false with errors must be reported, not hidden.',
    parameters: params({
      datasetPath: { type: 'string', description: 'Path to a dataset.json produced by geodata_apply.' },
      manifestPath: { type: 'string', description: 'Optional path to the matching manifest.json.' },
    }, ['datasetPath']),
    output: textOutput(10000),
    isConcurrencySafe: () => true,
    async execute(args, exec) {
      const cliArgs = ['validate', String(args.datasetPath)];
      if (args.manifestPath) cliArgs.push('--manifest', String(args.manifestPath));
      return runCli(cliArgs, exec);
    },
  });

  registerTool({
    name: 'geodata_batch',
    description: 'Deterministic multi-source batch preflight. Provide exactly one of manifest (batch JSON), directory (scanned for supported sources), or sources (array of paths or {id, source, rules?, coordinateSystem?}). Default apply=false only writes per-source plan.json and batch_report.json; status is ready/needs_review/failed. Pass apply=true only after user confirmation: it applies only sources with no needs_confirmation items and leaves the rest in review. Use the report to delegate needs_review sources to subagents, then aggregate questions for the user.',
    parameters: params({
      manifest: { type: 'string', description: 'Batch manifest JSON path (relative paths inside resolve from its directory).' },
      directory: { type: 'string', description: 'Directory of source files to scan.' },
      sources: { type: 'array', items: { type: 'string' }, description: 'Inline source paths (relative to the GeoDatasSkills root). For per-source rules use a manifest file or geodata_apply.' },
      outDir: { type: 'string', description: 'Directory for batch_report.json and per-source plan/job folders.' },
      coordinateSystem: { type: 'string', description: 'Default CRS label for all sources.' },
      apply: { type: 'boolean', description: 'Apply only sources whose plans have no needs_confirmation (default false).' },
      batchId: { type: 'string', description: 'Optional batch id. Only used with sources.' },
    }, ['outDir']),
    output: textOutput(20000),
    isConcurrencySafe: () => false,
    async execute(args, exec) {
      const provided = [args.manifest, args.directory, args.sources].filter((value) => value !== undefined && value !== null).length;
      if (provided !== 1) throw new Error('Provide exactly one of manifest, directory, or sources');
      let input;
      let cleanupDir = null;
      try {
        if (args.sources !== undefined) {
          if (!Array.isArray(args.sources)) throw new Error('sources must be an array of source paths');
          cleanupDir = await mkdtemp(path.join(os.tmpdir(), 'geodata-batch-'));
          input = path.join(cleanupDir, 'batch.json');
          const spec = {
            batch_id: args.batchId || `dsh-batch-${Date.now()}`,
            sources: args.sources.map((entry) => (typeof entry === 'string' ? { source: entry } : entry)),
          };
          if (args.coordinateSystem) spec.coordinate_system = args.coordinateSystem;
          await writeFile(input, JSON.stringify(spec, null, 2), 'utf8');
        } else {
          input = path.resolve(workspaceRoot, String(args.manifest ?? args.directory));
        }
        const cliArgs = ['batch', input, '--out-dir', String(args.outDir)];
        if (args.coordinateSystem) cliArgs.push('--coordinate-system', String(args.coordinateSystem));
        if (args.sources !== undefined) cliArgs.push('--base-dir', workspaceRoot);
        if (args.apply === true) cliArgs.push('--apply');
        return await runCli(cliArgs, exec, { timeoutMs: applyTimeout });
      } finally {
        if (cleanupDir) await rm(cleanupDir, { recursive: true, force: true });
      }
    },
  });
}
