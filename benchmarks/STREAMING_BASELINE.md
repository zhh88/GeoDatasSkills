# Streaming inspect / plan benchmark baseline

Measured on 2026-12-20, Windows, Python 3.13 (local dev machine), one run.

```bash
python benchmarks/bench_streaming.py --rows 200000 --stream-apply --pretty
```

| Metric | Value |
|---|---:|
| Synthetic CSV rows | 200,000 |
| CSV size | 22.19 MB |
| `inspect_source` elapsed | 1.684 s (~118,774 rows/s) |
| `inspect_source` tracemalloc peak | 1.62 MB |
| `plan_rules` elapsed | 2.404 s |
| `plan_rules` tracemalloc peak | 1.59 MB |
| `stream_apply_csv` elapsed (no tracing) | 28.695 s (~6,970 rows/s) |
| `stream_apply_csv` tracemalloc peak (separate run) | 41.4 MB |
| `stream_apply_csv` objects | 200,000 |
| `dataset.json` / `objects.ndjson` size | 185.70 MB / 185.69 MB |
| Rows retained for analysis | 2,000 (of 200,000) |
| Reported `record_count` | 200,000 (full incremental scan) |
| `sample_rows` returned | 3 |
| JSON output from inspect | 5,133 bytes |

`plan_rules` produced all 9 candidate field roles (`id, x, y, z, time, value, type, image, text`).

The stream-apply run also wrote `manifest.json` with a content hash equal to the
normal in-memory pipeline for small parity tests, and `quality_gate.passed=true`.
Peak memory was measured in a separate `--stream-memory` pass with tracemalloc
enabled; tracing slows that pass significantly (171.8 s for 200k rows), so the
elapsed-time row above is from the untraced run.

## How to read this

- The CSV is synthetic and generated inside a temporary directory by the benchmark script; nothing is committed.
- Memory is Python `tracemalloc` peak during the call. It is **not** OS RSS and should not be quoted as process memory.
- `inspect`/`plan` keep only the first 2,000 rows while scanning the full row count incrementally.
- `stream-apply` keeps bounded working memory (tracemalloc peak 41.4 MB for 200k rows / 186 MB output); it still keeps a set of all distinct object IDs to check duplicates and can therefore grow O(unique IDs) — documented limitation.
- The regular `apply` is unchanged and still materializes all objects in memory; use `stream-apply` for large CSV/TSV.
- Single run on one machine; use it to detect regressions, not as a cross-machine SLO. Re-run with `--rows 1000000` when needed.

## Regression command

```bash
python benchmarks/bench_streaming.py --rows 200000 --pretty
# include stream-apply timing:
python benchmarks/bench_streaming.py --rows 200000 --stream-apply --pretty
# include a separate tracemalloc memory pass (slow):
python benchmarks/bench_streaming.py --rows 200000 --stream-apply --stream-memory --pretty
```

The script exits non-zero only on runtime failure. Compare against the table above and record any material change in the PR/commit message.
