# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Deterministic multi-source batch preflight and (optionally) application.

Batch automation is conservative: by default it only inspects and plans every
source, writing ``plan.json`` per source plus a ``batch_report.json``. A source
is applied automatically only when ``apply=True`` and its plan has **no**
``needs_confirmation`` items. Anything uncertain is left in a review queue.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from .contracts import validate_dataset_dict
from .jobs import apply_job
from .planner import METADATA_ONLY_TYPES, plan_rules

SUPPORTED_EXTENSIONS = {
    ".csv",
    ".tsv",
    ".json",
    ".geojson",
    ".wkt",
    ".gpx",
    ".gpkg",
    ".tif",
    ".tiff",
    ".las",
    ".laz",
    ".kml",
    ".shp",
    ".glb",
    ".gltf",
}

RESOLVED_SOURCE_KEYS = ("source", "path")


def load_batch_spec(source: str | Path) -> tuple[dict[str, Any], Path]:
    """Load a batch manifest, or build one from a directory of files."""

    path = Path(source)
    if path.is_dir():
        files = sorted(
            item for item in path.iterdir() if item.is_file() and item.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        return (
            {"batch_id": path.name, "sources": [{"id": item.stem, "source": item.name} for item in files]},
            path.resolve(),
        )
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        raw = {"sources": raw}
    if not isinstance(raw, dict) or not isinstance(raw.get("sources"), list):
        raise ValueError("batch spec must be a JSON object with a 'sources' array, or a directory")
    return raw, path.resolve().parent


def _normalize_entry(entry: Any) -> dict[str, Any]:
    if isinstance(entry, str):
        return {"source": entry}
    if isinstance(entry, dict):
        return dict(entry)
    raise ValueError("each batch source must be a path string or an object")


def _resolve_path(value: str, base_dir: Path) -> str:
    path = Path(value)
    if not path.is_absolute():
        path = base_dir / path
    return str(path)


def _resolve_rules_sources(rules: Any, base_dir: Path) -> Any:
    if not isinstance(rules, dict):
        return rules
    resolved = dict(rules)
    bindings = resolved.get("modality_bindings")
    if isinstance(bindings, list):
        new_bindings = []
        for binding in bindings:
            if isinstance(binding, dict) and isinstance(binding.get("source"), str):
                binding = dict(binding)
                binding["source"] = _resolve_path(binding["source"], base_dir)
            new_bindings.append(binding)
        resolved["modality_bindings"] = new_bindings
    return resolved


def _unique_id(base: str, used: set[str]) -> str:
    candidate = base or "source"
    index = 2
    while candidate in used:
        candidate = f"{base}-{index}"
        index += 1
    used.add(candidate)
    return candidate


def run_batch(
    spec: dict[str, Any],
    out_dir: str | Path,
    *,
    base_dir: str | Path | None = None,
    coordinate_system: str | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Plan every source in *spec*, optionally apply unambiguous ones."""

    base = Path(base_dir).resolve() if base_dir is not None else Path.cwd()
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    batch_id = str(spec.get("batch_id") or f"batch-{uuid.uuid4().hex[:8]}")
    default_cs = coordinate_system if coordinate_system is not None else spec.get("coordinate_system")
    used_ids: set[str] = set()
    results: list[dict[str, Any]] = []

    for raw_entry in spec.get("sources", []):
        entry = _normalize_entry(raw_entry)
        raw_source = entry.get("source") or entry.get("path")
        if not isinstance(raw_source, str) or not raw_source:
            results.append({"id": _unique_id("invalid", used_ids), "status": "failed", "error": "source path is required"})
            continue
        source_id = _unique_id(str(entry.get("id") or Path(raw_source).stem), used_ids)
        source_path = _resolve_path(raw_source, base)
        source_dir = target / source_id
        result: dict[str, Any] = {"id": source_id, "source": source_path}
        try:
            source_dir.mkdir(parents=True, exist_ok=True)
            rules = _resolve_rules_sources(entry.get("rules"), base)
            cs = entry.get("coordinate_system", default_cs)
            plan = plan_rules(source_path, rules=rules, coordinate_system=cs)
            (source_dir / "plan.json").write_text(
                json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            confirmations = [item.get("topic", "unknown") for item in plan.get("needs_confirmation", [])]
            result.update(
                {
                    "source_type": plan.get("source_type"),
                    "plan": str(source_dir / "plan.json"),
                    "needs_confirmation": confirmations,
                    "warnings": plan.get("warnings", []),
                }
            )
            metadata_only = plan.get("source_type") in METADATA_ONLY_TYPES
            if metadata_only or confirmations:
                result["status"] = "needs_review"
            elif apply:
                draft_rules = plan.get("draft_rules") or {}
                (source_dir / "rules.json").write_text(
                    json.dumps(draft_rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
                )
                job = apply_job(
                    source_path,
                    source_dir / "job",
                    rules=draft_rules,
                    coordinate_system=cs,
                    dataset_id=f"{batch_id}-{source_id}",
                    rules_provided=bool(rules),
                )
                report = json.loads((source_dir / "job" / "dataset.json").read_text(encoding="utf-8"))
                validation = validate_dataset_dict(report)
                gate_failed = job.get("status") == "gate_failed"
                result.update(
                    {
                        "status": "applied" if validation["valid"] and not gate_failed else "failed",
                        "job_dir": job["job_dir"],
                        "artifacts": job["artifacts"],
                        "objects": job["objects"],
                        "invalid_objects": job["invalid_objects"],
                        "quality_warnings": job["quality_warnings"],
                        "quality_gate": job.get("quality_gate"),
                        "validation": {"valid": validation["valid"], "errors": validation["errors"]},
                    }
                )
                if gate_failed:
                    result["error"] = "quality gate failed: " + ", ".join(
                        (job.get("quality_gate") or {}).get("failed_checks") or []
                    )
            else:
                result["status"] = "ready"
        except Exception as exc:  # noqa: BLE001 - one bad source must not sink the whole batch
            result["status"] = "failed"
            result["error"] = f"{type(exc).__name__}: {exc}"
        results.append(result)

    summary = {
        "sources": len(results),
        "applied": sum(1 for item in results if item.get("status") == "applied"),
        "ready": sum(1 for item in results if item.get("status") == "ready"),
        "needs_review": sum(1 for item in results if item.get("status") == "needs_review"),
        "failed": sum(1 for item in results if item.get("status") == "failed"),
    }
    report: dict[str, Any] = {
        "batch_version": "1.0",
        "batch_id": batch_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "applied": bool(apply),
        "summary": summary,
        "sources": results,
    }
    report_path = target / "batch_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    report["report_path"] = str(report_path)
    return report
