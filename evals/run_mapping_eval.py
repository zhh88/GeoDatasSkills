#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Run the ground-truth field-mapping benchmark.

    python evals/run_mapping_eval.py [--pretty] [--min-accuracy 0.95]

The benchmark measures deterministic planner accuracy per role and groups
results by the planner's confidence bucket. Confidence is heuristic (not a
statistically calibrated probability yet); this report is the baseline for
calibration work.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from geodataskills.evals import run_mapping_eval_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the GeoDatasSkills field-mapping benchmark.")
    parser.add_argument("--cases", default=str(Path(__file__).resolve().parent / "mapping_cases.json"))
    parser.add_argument("--min-accuracy", type=float, default=0.95)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    report = run_mapping_eval_file(args.cases, repo_root=ROOT)
    print(json.dumps(report, ensure_ascii=False, indent=2 if args.pretty else None))
    ok = (
        report["accuracy"] >= args.min_accuracy
        and report["incorrect"] == 0
        and report["extra_mappings"] == 0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
