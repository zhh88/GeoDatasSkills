# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Golden eval harness for deterministic ingestion regressions.

Cases live in ``evals/cases.json`` and only use synthetic data. Expected
values use "subset" semantics: dict expectations may specify a subset of keys,
list expectations must appear in the actual list, scalars must match exactly.
"""

from __future__ import annotations

import copy
import importlib.util
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .skill import GeoDataIngestionSkill


def _resolve_rules(rules: dict[str, Any] | None, repo_root: Path) -> dict[str, Any] | None:
    if not rules:
        return None
    resolved = copy.deepcopy(rules)
    for binding in resolved.get("modality_bindings", []) or []:
        source = binding.get("source")
        if source and not Path(source).is_absolute():
            binding["source"] = str((repo_root / source).resolve())
    return resolved


def summarize_dataset(dataset: Any) -> dict[str, Any]:
    report = dataset.report
    statistics = dataset.statistics
    field_map: dict[str, str | None] = {}
    event_codes: set[str] = set()
    if report is not None:
        for decision in report.field_decisions:
            field_map[decision.role] = decision.field
        event_codes = {event.code for event in report.events}
    categories = Counter(
        obj.semantic.category for obj in dataset.objects if obj.semantic is not None and obj.semantic.category
    )
    return {
        "schema_version": dataset.schema_version,
        "object_count": len(dataset.objects),
        "valid_count": sum(1 for obj in dataset.objects if obj.quality is not None and obj.quality.valid),
        "invalid_count": sum(1 for obj in dataset.objects if obj.quality is not None and not obj.quality.valid),
        "filtered_count": report.filtered_count if report else 0,
        "repaired_count": report.repaired_count if report else 0,
        "input_count": statistics.input_count if statistics else 0,
        "geometry_types": dict(statistics.geometry_types) if statistics else {},
        "source_types": dict(statistics.source_types) if statistics else {},
        "modality_count": sum(len(obj.modality) for obj in dataset.objects),
        "semantic_count": sum(
            1 for obj in dataset.objects if obj.semantic is not None and (obj.semantic.category or obj.semantic.tags)
        ),
        "categories": dict(categories),
        "warning_count": sum(len(obj.quality.warnings) for obj in dataset.objects if obj.quality is not None),
        "event_codes": sorted(event_codes),
        "field_map": {role: field for role, field in field_map.items() if field},
        "ids": [obj.id for obj in dataset.objects],
        "crs_labels": sorted(
            {obj.geometry.spatial_ref for obj in dataset.objects if obj.geometry.spatial_ref}
        ),
        "time_range_present": dataset.time_range is not None,
    }


def compare_expectation(expected: Any, actual: Any, path: str = "$") -> list[str]:
    mismatches: list[str] = []
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"{path}: expected an object, got {type(actual).__name__}"]
        for key, expected_value in expected.items():
            if key not in actual:
                mismatches.append(f"{path}.{key}: missing in actual")
                continue
            mismatches.extend(compare_expectation(expected_value, actual[key], f"{path}.{key}"))
        return mismatches
    if isinstance(expected, list):
        if not isinstance(actual, list):
            return [f"{path}: expected an array, got {type(actual).__name__}"]
        for item in expected:
            if item not in actual:
                mismatches.append(f"{path}: expected item {item!r} not found in {actual!r}")
        return mismatches
    if expected != actual:
        mismatches.append(f"{path}: expected {expected!r}, got {actual!r}")
    return mismatches


def run_eval_cases(cases: list[dict[str, Any]], *, repo_root: str | Path) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    skill = GeoDataIngestionSkill()
    results: list[dict[str, Any]] = []
    for case in cases:
        case_id = case.get("id", "<unnamed>")
        requires = case.get("requires") or []
        if isinstance(requires, str):
            requires = [requires]
        missing = [name for name in requires if importlib.util.find_spec(name) is None]
        if missing:
            results.append(
                {
                    "id": case_id,
                    "passed": True,
                    "skipped": True,
                    "reason": f"missing optional dependency: {', '.join(missing)}",
                    "mismatches": [],
                }
            )
            continue
        try:
            source = case["source"]
            source_path = Path(source)
            if not source_path.is_absolute():
                source_path = root / source_path
            rules = _resolve_rules(case.get("rules"), root)
            dataset = skill.ingest(
                source_path,
                coordinate_system=case.get("coordinate_system"),
                dataset_id=case.get("dataset_id") or f"eval-{case_id}",
                rules=rules,
            )
            actual = summarize_dataset(dataset)
            mismatches = compare_expectation(case.get("expect", {}), actual)
            results.append({"id": case_id, "passed": not mismatches, "mismatches": mismatches})
        except Exception as exc:  # noqa: BLE001 - the harness reports, never hides, failures
            results.append({"id": case_id, "passed": False, "mismatches": [f"exception: {type(exc).__name__}: {exc}"]})
    passed = sum(1 for result in results if result["passed"] and not result.get("skipped"))
    skipped = sum(1 for result in results if result.get("skipped"))
    return {
        "eval_version": "1.0",
        "total": len(results),
        "passed": passed,
        "skipped": skipped,
        "failed": len(results) - passed - skipped,
        "results": results,
    }


def run_eval_file(path: str | Path, *, repo_root: str | Path | None = None) -> dict[str, Any]:
    cases_path = Path(path).resolve()
    payload = json.loads(cases_path.read_text(encoding="utf-8"))
    cases = payload.get("cases", payload) if isinstance(payload, dict) else payload
    root = Path(repo_root).resolve() if repo_root is not None else cases_path.parents[1]
    return run_eval_cases(cases, repo_root=root)


def confidence_bucket(confidence: float) -> str:
    if confidence >= 0.9:
        return "ge_0.9"
    if confidence >= 0.7:
        return "0.7_to_0.9"
    if confidence >= 0.45:
        return "0.45_to_0.7"
    return "lt_0.45"


def run_mapping_cases(cases: list[dict[str, Any]], *, repo_root: str | Path) -> dict[str, Any]:
    """Evaluate inferred field roles against ground-truth mappings.

    Confidence values from the planner are heuristic scores today. Grouping
    accuracy by confidence bucket is the first calibration baseline: the
    ``>= 0.9`` bucket is expected to be near-perfect before thresholds are
    raised.
    """

    from .planner import plan_rules

    root = Path(repo_root).resolve()
    bucket_stats: dict[str, dict[str, int]] = {}
    results: list[dict[str, Any]] = []
    total_roles = correct = 0
    total_extras = 0
    passed_cases = 0
    for case in cases:
        case_id = case.get("id", "<unnamed>")
        expected = case.get("expected") or {}
        try:
            source = Path(case["source"])
            if not source.is_absolute():
                source = root / source
            plan = plan_rules(source, coordinate_system=case.get("coordinate_system", "EPSG:4326"))
            actual = dict((plan.get("draft_rules") or {}).get("fields") or {})
            field_plan = {entry["role"]: entry for entry in plan.get("field_plan", [])}
            roles: dict[str, dict[str, Any]] = {}
            case_correct = 0
            for role, expected_field in expected.items():
                got = actual.get(role)
                good = got == expected_field
                confidence = float((field_plan.get(role) or {}).get("confidence", 0.0))
                bucket = confidence_bucket(confidence)
                bucket_stats.setdefault(bucket, {"total": 0, "correct": 0})
                bucket_stats[bucket]["total"] += 1
                if good:
                    correct += 1
                    case_correct += 1
                    bucket_stats[bucket]["correct"] += 1
                total_roles += 1
                roles[role] = {
                    "expected": expected_field,
                    "actual": got,
                    "correct": good,
                    "confidence": confidence,
                    "bucket": bucket,
                }
            extras = {role: field for role, field in actual.items() if role not in expected}
            total_extras += len(extras)
            case_passed = case_correct == len(expected) and not extras
            if case_passed:
                passed_cases += 1
            results.append(
                {
                    "id": case_id,
                    "passed": case_passed,
                    "roles": roles,
                    "extra_mappings": extras,
                    "streamed": bool(plan.get("streamed")),
                }
            )
        except Exception as exc:  # noqa: BLE001
            results.append({"id": case_id, "passed": False, "error": f"{type(exc).__name__}: {exc}"})
            total_roles += len(expected)

    by_confidence = {}
    for bucket, counts in sorted(bucket_stats.items()):
        by_confidence[bucket] = {
            **counts,
            "accuracy": round(counts["correct"] / counts["total"], 4) if counts["total"] else None,
        }
    return {
        "mapping_eval_version": "1.0",
        "total_cases": len(cases),
        "passed_cases": passed_cases,
        "roles_evaluated": total_roles,
        "correct": correct,
        "incorrect": total_roles - correct,
        "extra_mappings": total_extras,
        "accuracy": round(correct / total_roles, 4) if total_roles else 0.0,
        "by_confidence": by_confidence,
        "results": results,
    }


def run_mapping_eval_file(path: str | Path, *, repo_root: str | Path | None = None) -> dict[str, Any]:
    cases_path = Path(path).resolve()
    payload = json.loads(cases_path.read_text(encoding="utf-8"))
    cases = payload.get("cases", []) if isinstance(payload, dict) else payload
    root = Path(repo_root).resolve() if repo_root is not None else cases_path.parents[1]
    return run_mapping_cases(cases, repo_root=root)
