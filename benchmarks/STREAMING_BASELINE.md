# Streaming inspect / plan benchmark baseline

Measured on 2026-12-20, Windows, Python 3.13 (local dev machine), one run.

```bash
python benchmarks/bench_streaming.py --rows 200000 --pretty
```

| Metric | Value |
|---|---:|
| Synthetic CSV rows | 200,000 |
| CSV size | 22.19 MB |
| `inspect_source` elapsed | 1.745 s (~114,619 rows/s) |
| `inspect_source` tracemalloc peak | 1.62 MB |
| `plan_rules` elapsed | 2.786 s |
| `plan_rules` tracemalloc peak | 1.59 MB |
| Rows retained for analysis | 2,000 (of 200,000) |
| Reported `record_count` | 200,000 (full incremental scan) |
| `sample_rows` returned | 3 |
| JSON output from inspect | 5,133 bytes |

`plan_rules` produced all 9 candidate field roles (`id, x, y, z, time, value, type, image, text`).

## How to read this

- The CSV is synthetic and generated inside a temporary directory by the benchmark script; nothing is committed.
- Memory is Python `tracemalloc` peak during the call. It is **not** OS RSS and should not be quoted as process memory.
- This baseline proves the **bounded-memory inspect/plan path for CSV/TSV**: only the first 2,000 rows are kept while the full row count is scanned incrementally.
- It does **not** claim streaming `apply` yet. Full `apply` still materializes output objects in memory and is the next P0 slice.
- Single run on one machine; use it to detect regressions, not as a cross-machine SLO. Re-run with `--rows 1000000` when needed.

## Regression command

```bash
python benchmarks/bench_streaming.py --rows 200000 --pretty
```

The script exits non-zero only on runtime failure. Compare against the table above and record any material change in the PR/commit message.
