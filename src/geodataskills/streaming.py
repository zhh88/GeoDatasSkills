# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Bounded-memory helpers for very large tabular sources.

``inspect`` and ``plan`` only need schema statistics and a sample of rows. They
previously loaded every CSV row into a list before profiling. This module keeps
only the first ``analyze_limit`` rows in memory while still counting the full
file row by row, so the planning step stays bounded on large CSV/TSV exports.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

DEFAULT_ANALYZE_LIMIT = 2000
STREAMABLE_SUFFIXES = {".csv", ".tsv"}


def stream_csv_sample(
    source: str | Path,
    *,
    analyze_limit: int = DEFAULT_ANALYZE_LIMIT,
    max_scan_rows: int | None = None,
) -> dict[str, Any] | None:
    """Return a bounded sample + total count for a CSV/TSV path.

    Returns ``None`` for other file types. ``sampled`` is true when the file
    had more rows than ``analyze_limit``. With ``max_scan_rows`` the scan (and
    ``record_count``) stops early and ``scan_truncated`` is true.
    """

    path = Path(source)
    if path.suffix.lower() not in STREAMABLE_SUFFIXES or not path.is_file():
        return None
    source_type = "tsv" if path.suffix.lower() == ".tsv" else "csv"
    delimiter = "\t" if source_type == "tsv" else ","
    analyze_limit = max(1, int(analyze_limit))
    records: list[dict[str, Any]] = []
    total = 0
    truncated = False
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        for row in reader:
            total += 1
            if len(records) < analyze_limit:
                records.append(row)
            if max_scan_rows is not None and total >= max_scan_rows:
                truncated = True
                break
    return {
        "source_type": source_type,
        "original_name": path.name,
        "records": records,
        "record_count": total,
        "analyzed_records": len(records),
        "sampled": total > len(records),
        "scan_truncated": truncated,
    }
