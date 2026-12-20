#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Run the public golden eval cases: python evals/run_evals.py [--cases ...] [--pretty]."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from geodataskills.evals import run_eval_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run GeoDatasSkills golden eval cases.")
    parser.add_argument("--cases", default=str(Path(__file__).resolve().parent / "cases.json"))
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    report = run_eval_file(args.cases, repo_root=ROOT)
    print(json.dumps(report, ensure_ascii=False, indent=2 if args.pretty else None))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
