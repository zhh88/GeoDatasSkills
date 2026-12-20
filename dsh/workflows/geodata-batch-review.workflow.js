// DSH workflow script body: geodata-batch-review
// Pass this file's text as the `script` argument of the `workflow` tool.
// Required args: { sources: [{ id, source, plan, needsConfirmation? }], batchId?, concurrency? }
// The script is read-only: every child is told NOT to apply or modify files.

const sources = Array.isArray(args?.sources) ? args.sources : [];
if (sources.length === 0) {
  throw new Error('args.sources must be a non-empty array of { id, source, plan } objects');
}
for (const entry of sources) {
  if (!entry || typeof entry.id !== 'string' || typeof entry.source !== 'string' || typeof entry.plan !== 'string') {
    throw new Error('each args.sources entry needs string id, source and plan');
  }
}
const requested = Number.isInteger(args.concurrency) ? args.concurrency : 8;
const concurrency = Math.max(1, Math.min(8, requested));

const reviewSchema = {
  type: 'object',
  properties: {
    source_id: { type: 'string', description: 'The source id from the prompt.' },
    summary: { type: 'string', description: 'source_type, mapping confidence and important warnings.' },
    questions: { type: 'array', items: { type: 'string' }, description: '1-3 concise questions for the user; [] if nothing needs confirmation.' },
    suggested_rule_changes: { type: 'object', description: 'Suggested RuleProfile changes, or {}.', additionalProperties: true },
  },
  required: ['source_id', 'summary', 'questions', 'suggested_rule_changes'],
  additionalProperties: false,
};

function promptFor(entry, batchId) {
  const lines = [
    'You are reviewing ONE data source in a GeoDatasSkills batch. This is READ-ONLY: do not run apply, do not modify files, do not write datasets.',
    `Batch: ${batchId ?? '(unnamed)'}`,
    `Source id: ${entry.id}`,
    `Source path: ${entry.source}`,
    `Plan JSON path: ${entry.plan}`,
  ];
  if (Array.isArray(entry.needsConfirmation) && entry.needsConfirmation.length > 0) {
    lines.push(`Plan needs_confirmation topics: ${entry.needsConfirmation.join(', ')}`);
  }
  lines.push(
    'Read the plan JSON file with your file tools. If needed, call geodata_inspect for the source to get more evidence.',
    'In summary state the source_type, candidate x/y (or geometry-native adapter) mapping with confidence/evidence, and important warnings.',
    'In questions list 1-3 concise, answerable questions for the user about CRS, coordinate fields, units, required fields, missing values or filtering. If nothing needs confirmation, return an empty questions array.',
    'In suggested_rule_changes put a JSON object with any suggested RuleProfile changes (or {}).',
    'Never assume a CRS, unit or coordinate meaning. Never invent field names. If the source is metadata-only, say so clearly. Do not run apply.'
  );
  return lines.join('\n');
}

phase('source review');
const reviews = [];
for (let start = 0; start < sources.length; start += concurrency) {
  const wave = sources.slice(start, start + concurrency);
  log(`review wave ${Math.floor(start / concurrency) + 1}: ${wave.length} source(s)`);
  const waveResults = await parallel(
    wave.map((entry) => () =>
      agent(promptFor(entry, args.batchId ?? null), {
        label: `geodata review: ${entry.id}`,
        phase: 'source review',
        schema: reviewSchema,
      })
    )
  );
  waveResults.forEach((raw, index) => {
    const entry = wave[index];
    if (raw === null || raw === undefined) {
      reviews.push({
        source_id: entry.id,
        ok: false,
        summary: 'subagent returned no result',
        questions: [],
        suggested_rule_changes: {},
      });
      return;
    }
    const record = typeof raw === 'object' && !Array.isArray(raw) ? raw : { summary: String(raw) };
    reviews.push({
      source_id: entry.id,
      ok: true,
      summary: typeof record.summary === 'string' ? record.summary : '',
      questions: Array.isArray(record.questions) ? record.questions.map((question) => String(question)) : [],
      suggested_rule_changes:
        record.suggested_rule_changes && typeof record.suggested_rule_changes === 'object' && !Array.isArray(record.suggested_rule_changes)
          ? record.suggested_rule_changes
          : {},
    });
  });
}

const seen = new Set();
const aggregatedQuestions = [];
for (const review of reviews) {
  for (const question of review.questions) {
    const key = question.trim();
    if (key && !seen.has(key)) {
      seen.add(key);
      aggregatedQuestions.push(key);
    }
  }
}

return {
  workflow: 'geodata-batch-review',
  batchId: args.batchId ?? null,
  total: sources.length,
  reviewed: reviews.filter((review) => review.ok).length,
  failed: reviews.filter((review) => !review.ok).length,
  aggregatedQuestions,
  reviews,
};
