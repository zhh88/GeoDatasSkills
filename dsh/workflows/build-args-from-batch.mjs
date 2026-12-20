#!/usr/bin/env node
/**
 * Build workflow args from a GeoDatasSkills batch_report.json.
 *
 * Usage:
 *   node dsh/workflows/build-args-from-batch.mjs <batch_report.json> [--all] [--out <args.json>]
 *
 * Default selects only sources with status "needs_review". --all includes every source.
 */

import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const absolute = (value) => (path.isAbsolute(value) ? value : path.resolve(process.cwd(), value));

const argv = process.argv.slice(2);
if (argv.length === 0) {
  console.error('usage: node build-args-from-batch.mjs <batch_report.json> [--all] [--out <args.json>]');
  process.exit(2);
}
const reportPath = argv[0];
const includeAll = argv.includes('--all');
const outIndex = argv.indexOf('--out');
const outPath = outIndex >= 0 ? argv[outIndex + 1] : null;

const report = JSON.parse(readFileSync(reportPath, 'utf8'));
const allSources = Array.isArray(report.sources) ? report.sources : [];
const selected = allSources.filter((item) => includeAll || item.status === 'needs_review');
const args = {
  batchId: report.batch_id ?? null,
  sources: selected
    .filter((item) => typeof item.source === 'string' && typeof item.plan === 'string')
    .map((item) => ({
      id: String(item.id),
      source: absolute(item.source),
      plan: absolute(item.plan),
      needsConfirmation: Array.isArray(item.needs_confirmation) ? item.needs_confirmation : [],
      warnings: Array.isArray(item.warnings) ? item.warnings : [],
    })),
};

const text = `${JSON.stringify(args, null, 2)}\n`;
if (outPath) {
  writeFileSync(outPath, text, 'utf8');
  console.log(`wrote ${selected.length} source(s) to ${outPath}`);
} else {
  process.stdout.write(text);
}
