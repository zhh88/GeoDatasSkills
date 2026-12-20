# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Post-normalization quality gate.

The gate is deterministic, cheap and designed for CI / batch use: invalid
ratios, warning counts, duplicate object IDs and mixed CRS labels are checked
against ``RuleProfile.quality_gate``. A result is always attached to
``dataset.report.quality_gate`` so downstream tools can audit it.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from .models import UnifiedSpatialObject
from .rules import QualityGateRules


def evaluate_quality_gate(objects: list[UnifiedSpatialObject], rules: QualityGateRules | None = None) -> dict[str, Any]:
    gate = rules or QualityGateRules()
    count = len(objects)
    invalid_count = sum(1 for obj in objects if obj.quality is not None and not obj.quality.valid)
    warning_count = sum(len(obj.quality.warnings) for obj in objects if obj.quality is not None)
    id_counts = Counter(obj.id for obj in objects)
    duplicate_ids = sorted(item for item, occurrences in id_counts.items() if occurrences > 1)
    crs_labels = sorted({str(obj.geometry.spatial_ref) for obj in objects if obj.geometry.spatial_ref})
    metrics = {
        "object_count": count,
        "invalid_count": invalid_count,
        "invalid_ratio": round(invalid_count / count, 6) if count else 0.0,
        "warning_count": warning_count,
        "duplicate_ids": duplicate_ids,
        "crs_labels": crs_labels,
    }
    return evaluate_quality_gate_metrics(metrics, gate)


def evaluate_quality_gate_metrics(metrics: dict[str, Any], rules: QualityGateRules | None = None) -> dict[str, Any]:
    """Build the gate result from pre-aggregated streaming-safe metrics.

    ``metrics`` needs ``object_count``, ``invalid_count``, ``invalid_ratio``,
    ``warning_count``, ``duplicate_ids`` and ``crs_labels``.
    """

    gate = rules or QualityGateRules()
    invalid_ratio = float(metrics.get("invalid_ratio", 0.0))
    invalid_count = int(metrics.get("invalid_count", 0))
    warning_count = int(metrics.get("warning_count", 0))
    duplicate_ids = list(metrics.get("duplicate_ids") or [])
    crs_labels = list(metrics.get("crs_labels") or [])
    count = int(metrics.get("object_count", 0))

    checks: list[dict[str, Any]] = []
    if gate.require_unique_ids:
        checks.append(
            {
                "id": "unique_ids",
                "passed": not duplicate_ids,
                "actual": len(duplicate_ids),
                "limit": 0,
                "duplicate_ids": duplicate_ids[:50],
            }
        )
    checks.append(
        {
            "id": "crs_consistent",
            "passed": len(crs_labels) <= 1,
            "actual": crs_labels,
            "limit": 1,
        }
    )
    if gate.max_invalid_ratio is not None:
        checks.append(
            {
                "id": "invalid_ratio",
                "passed": invalid_ratio <= gate.max_invalid_ratio,
                "actual": invalid_ratio,
                "limit": gate.max_invalid_ratio,
            }
        )
    if gate.max_warning_count is not None:
        checks.append(
            {
                "id": "warning_count",
                "passed": warning_count <= gate.max_warning_count,
                "actual": warning_count,
                "limit": gate.max_warning_count,
            }
        )
    failed = [item["id"] for item in checks if not item["passed"]]
    return {
        "passed": not failed,
        "enforced": bool(gate.fail_on_violation),
        "failed_checks": failed,
        "checks": checks,
        "metrics": {
            "object_count": count,
            "invalid_count": invalid_count,
            "invalid_ratio": invalid_ratio,
            "warning_count": warning_count,
            "duplicate_id_count": len(duplicate_ids),
            "crs_labels": crs_labels,
        },
    }
