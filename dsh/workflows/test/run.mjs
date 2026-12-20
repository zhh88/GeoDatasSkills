/**
 * Syntax + behavior test for the DSH geodata-batch-review workflow template.
 * Run from the repo root: node dsh/workflows/test/run.mjs
 */
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const script = await readFile(new URL('../geodata-batch-review.workflow.js', import.meta.url), 'utf8');

function makeHooks() {
  const state = { active: 0, peak: 0, calls: [], phases: [], logs: [] };
  const hooks = {
    async agent(prompt, options) {
      state.calls.push({ prompt, options });
      state.active += 1;
      state.peak = Math.max(state.peak, state.active);
      await new Promise((resolve) => setTimeout(resolve, 5));
      state.active -= 1;
      const match = prompt.match(/Source id: (.+)/);
      const sourceId = match ? match[1].trim() : '';
      if (sourceId === 'bad') return null;
      return {
        source_id: sourceId,
        summary: `reviewed ${sourceId}`,
        questions: [`Q for ${sourceId}`],
        suggested_rule_changes: {},
      };
    },
    parallel(thunks) {
      return Promise.all(thunks.map((thunk) => thunk()));
    },
    pipeline(items, ...stages) {
      return Promise.all(items.map(async (item, index) => {
        let value = item;
        for (const stage of stages) value = await stage(value, item, index);
        return value;
      }));
    },
    phase(title) { state.phases.push(title); },
    log(message) { state.logs.push(message); },
  };
  return { hooks, state };
}

const { hooks, state } = makeHooks();
const fn = new AsyncFunction('agent', 'parallel', 'pipeline', 'phase', 'log', 'args', script);
const sources = Array.from({ length: 10 }, (_, index) => ({
  id: `s${index}`,
  source: `/data/s${index}.csv`,
  plan: `/data/plan-${index}.json`,
  needsConfirmation: [],
}));
const result = await fn(
  hooks.agent, hooks.parallel, hooks.pipeline, hooks.phase, hooks.log,
  { batchId: 'demo', sources, concurrency: 3 },
);
assert.equal(result.workflow, 'geodata-batch-review');
assert.equal(result.total, 10);
assert.equal(result.reviewed, 10);
assert.equal(result.failed, 0);
assert.equal(state.calls.length, 10);
assert.ok(state.peak <= 3, `peak concurrency ${state.peak} should be <= 3`);
assert.equal(result.aggregatedQuestions.length, 10);
assert.equal(result.reviews[0].source_id, 's0');
assert.equal(result.reviews[9].source_id, 's9');
assert.ok(state.phases.includes('source review'));

// Null child results are reported per source instead of failing the whole run.
const second = makeHooks();
const fn2 = new AsyncFunction('agent', 'parallel', 'pipeline', 'phase', 'log', 'args', script);
const partial = await fn2(
  second.hooks.agent, second.hooks.parallel, second.hooks.pipeline, second.hooks.phase, second.hooks.log,
  { batchId: 'partial', sources: [
    { id: 'bad', source: '/data/bad.csv', plan: '/data/bad.json' },
    { id: 'good', source: '/data/good.csv', plan: '/data/good.json' },
  ], concurrency: 8 },
);
assert.equal(partial.reviewed, 1);
assert.equal(partial.failed, 1);
assert.equal(partial.reviews[0].ok, false);
assert.equal(partial.reviews[1].ok, true);

// Missing sources is a loud script error, not a silent empty result.
const fn3 = new AsyncFunction('agent', 'parallel', 'pipeline', 'phase', 'log', 'args', script);
await assert.rejects(
  () => fn3(second.hooks.agent, second.hooks.parallel, second.hooks.pipeline, second.hooks.phase, second.hooks.log, { sources: [] }),
  /args\.sources/,
);

console.log('geodata workflow template tests passed: 10-source waves, null-child handling, empty-args error');
