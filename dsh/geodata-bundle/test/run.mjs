/**
 * Pure-Node test for the GeoDatasSkills DSH Host bundle (no DSH runtime needed).
 * Run from the repo root: node dsh/geodata-bundle/test/run.mjs
 */
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { apply } from '../index.js';

const tools = new Map();
const ctx = {
  tools: {
    register(definition) {
      tools.set(definition.name, definition);
      return () => tools.delete(definition.name);
    },
  },
  effect(fn) {
    return fn();
  },
};

apply(ctx, {});
assert.deepEqual(
  [...tools.keys()].sort(),
  ['geodata_apply', 'geodata_batch', 'geodata_inspect', 'geodata_plan', 'geodata_validate'],
);

const inspect = await tools.get('geodata_inspect').execute(
  { source: 'examples/sample_points.csv', coordinateSystem: 'EPSG:4326' },
  {},
);
assert.equal(inspect.source_type, 'csv');
assert.equal(inspect.record_count, 3);
assert.equal(inspect.inferred_mapping.x, 'lng');
assert.equal(inspect.warnings.length, 0);

const plan = await tools.get('geodata_plan').execute(
  { source: 'examples/sample_points.csv', coordinateSystem: 'EPSG:4326' },
  {},
);
assert.equal(plan.draft_rules.fields.x, 'lng');
assert.equal(plan.draft_rules.fields.y, 'lat');
assert.deepEqual(plan.needs_confirmation, []);
assert.ok(Array.isArray(plan.field_plan));

const planWithoutCrs = await tools.get('geodata_plan').execute({ source: 'examples/sample_points.csv' }, {});
assert.ok(planWithoutCrs.needs_confirmation.some((item) => item.topic === 'crs'));

const tmp = await mkdtemp(path.join(os.tmpdir(), 'geodata-dsh-bundle-test-'));
try {
  const outDir = path.join(tmp, 'job');
  const applied = await tools.get('geodata_apply').execute(
    {
      source: 'examples/sample_points.csv',
      outDir,
      rules: plan.draft_rules,
      coordinateSystem: 'EPSG:4326',
      datasetId: 'bundle-test',
    },
    {},
  );
  assert.equal(applied.status, 'ok');
  assert.equal(applied.objects, 3);
  const dataset = JSON.parse(await readFile(path.join(outDir, 'dataset.json'), 'utf8'));
  assert.equal(dataset.schema_version, '1.1');
  assert.equal(dataset.objects.length, 3);
  const manifest = JSON.parse(await readFile(path.join(outDir, 'manifest.json'), 'utf8'));
  assert.equal(manifest.engine.name, 'geodataskills');

  const validation = await tools.get('geodata_validate').execute(
    { datasetPath: path.join(outDir, 'dataset.json'), manifestPath: path.join(outDir, 'manifest.json') },
    {},
  );
  assert.equal(validation.valid, true);
  assert.equal(validation.manifest.valid, true);

  // Tampered dataset should come back valid:false (structured result, not a thrown error).
  const tamperedPath = path.join(tmp, 'tampered.json');
  const tampered = { ...dataset, objects: dataset.objects.slice(0, 1) };
  await (await import('node:fs/promises')).writeFile(tamperedPath, JSON.stringify(tampered), 'utf8');
  const tamperedValidation = await tools.get('geodata_validate').execute({ datasetPath: tamperedPath }, {});
  assert.equal(tamperedValidation.valid, false);
  assert.ok(tamperedValidation.errors.length > 0);

  const batchOut = path.join(tmp, 'batch');
  const batch = await tools.get('geodata_batch').execute(
    { manifest: 'examples/sample_batch.json', outDir: batchOut },
    {},
  );
  assert.equal(batch.summary.ready, 3);
  assert.equal(batch.summary.needs_review, 1);
  assert.equal(batch.summary.applied, 0);
  assert.ok((await readFile(path.join(batchOut, 'batch_report.json'), 'utf8')).length > 10);

  const inlineOut = path.join(tmp, 'inline-batch');
  const inline = await tools.get('geodata_batch').execute(
    { sources: ['examples/sample_points.csv'], coordinateSystem: 'EPSG:4326', outDir: inlineOut, apply: true },
    {},
  );
  assert.equal(inline.summary.applied, 1);
  assert.equal(inline.summary.failed, 0);

  console.log('geodata bundle tool tests passed:', [...tools.keys()].sort().join(', '));
} finally {
  await rm(tmp, { recursive: true, force: true });
}
