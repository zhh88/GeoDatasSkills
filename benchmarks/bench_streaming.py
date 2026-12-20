#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Measure bounded-memory inspect/plan on a synthetic large CSV.

Usage:
    python benchmarks/bench_streaming.py --rows 200000
    python benchmarks/bench_streaming.py --rows 1000000 --pretty

The CSV is generated in a temporary directory and removed at exit. Peak memory
is Python's tracemalloc peak for the inspect_source() call itself (the planner
keeps only the first 2000 rows; the row count is still scanned incrementally).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from geodataskills.planner import inspect_source, plan_rules  # noqa: E402
from geodataskills.stream_apply import stream_apply_csv  # noqa: E402


def _write_csv(path: Path, rows: int) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("id,lng,lat,height,risk,type,time,photo,description\n")
        for index in range(rows):
            handle.write(
                f"P{index:06d},{120 + index * 0.000001:.6f},{30 + index * 0.000001:.6f},12,"
                f"{index % 100},zone-{index % 3},2026-06-20 10:00:00,photos/p{index:06d}.jpg,"
                f"temperature monitoring point {index}\n"
            )


def _measure(func) -> tuple[dict, float, float, int]:
    tracemalloc.start()
    started = time.perf_counter()
    result = func()
    elapsed = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, elapsed, round(peak / (1024 * 1024), 2), len(json.dumps(result, ensure_ascii=False))


def main() -> int:
    parser = argparse.ArgumentParser(description="Streaming inspect/plan benchmark.")
    parser.add_argument("--rows", type=int, default=200_000)
    parser.add_argument("--stream-apply", action="store_true", help="Also time bounded-memory stream-apply CSV.")
    parser.add_argument("--stream-memory", action="store_true", help="With --stream-apply, also run a tracemalloc pass for peak memory.")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="geodataskills-bench-") as tmp:
        path = Path(tmp) / "bench.csv"
        generated = time.perf_counter()
        _write_csv(path, args.rows)
        generate_seconds = round(time.perf_counter() - generated, 2)

        inspect_result, inspect_seconds, inspect_peak_mb, inspect_json_bytes = _measure(
            lambda: inspect_source(path)
        )
        plan_result, plan_seconds, plan_peak_mb, _plan_json_bytes = _measure(
            lambda: plan_rules(path, coordinate_system="EPSG:4326")
        )
        stream_section = None
        if args.stream_apply:
            stream_dir = Path(tmp) / "stream-job"
            started = time.perf_counter()
            stream_result = stream_apply_csv(
                path,
                stream_dir,
                coordinate_system="EPSG:4326",
                dataset_id="bench-stream",
                output_mode="standard",
            )
            stream_seconds = time.perf_counter() - started
            stream_section = {
                "seconds": round(stream_seconds, 3),
                "rows_per_second": round(args.rows / stream_seconds) if stream_seconds else None,
                "objects": stream_result["objects"],
                "status": stream_result["status"],
                "dataset_mb": round((stream_dir / "dataset.json").stat().st_size / (1024 * 1024), 2),
                "objects_ndjson_mb": round((stream_dir / "objects.ndjson").stat().st_size / (1024 * 1024), 2),
                "report_events_truncated": stream_result.get("report_events_truncated"),
                "quality_gate_passed": stream_result.get("quality_gate", {}).get("passed"),
            }
            if args.stream_memory:
                _mem_result, mem_seconds, mem_peak_mb, _ = _measure(
                    lambda: stream_apply_csv(
                        path,
                        Path(tmp) / "stream-job-mem",
                        coordinate_system="EPSG:4326",
                        dataset_id="bench-stream",
                        output_mode="standard",
                    )
                )
                stream_section["tracemalloc_peak_mb"] = mem_peak_mb
                stream_section["tracemalloc_run_seconds"] = round(mem_seconds, 3)
        csv_mb = round(path.stat().st_size / (1024 * 1024), 2)

    report = {
        "benchmark": "streaming-inspect-plan",
        "rows": args.rows,
        "csv_mb": csv_mb,
        "generate_seconds": generate_seconds,
        "inspect": {
            "seconds": round(inspect_seconds, 3),
            "rows_per_second": round(args.rows / inspect_seconds) if inspect_seconds else None,
            "peak_mb": inspect_peak_mb,
            "streamed": inspect_result.get("streamed"),
            "sampled": inspect_result.get("sampled"),
            "record_count": inspect_result.get("record_count"),
            "analyzed_records": inspect_result.get("analyzed_records"),
            "sample_rows": len(inspect_result.get("sample_rows") or []),
            "json_bytes": inspect_json_bytes,
        },
        "plan": {
            "seconds": round(plan_seconds, 3),
            "peak_mb": plan_peak_mb,
            "streamed": plan_result.get("streamed"),
            "analyzed_records": plan_result.get("analyzed_records"),
            "draft_fields": sorted((plan_result.get("draft_rules") or {}).get("fields", {})),
        },
        "stream_apply": stream_section,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
