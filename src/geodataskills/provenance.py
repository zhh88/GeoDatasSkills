# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Replay and diff helpers for reproducible GeoDatasSkills jobs.

``job.json`` (written by ``jobs.apply_job``) holds the invocation request,
while ``rules.json`` holds the effective RuleProfile. Together with the source
file this is enough to re-run a job and compare its output content hash.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from .jobs import apply_job
from .manifest import _reproducible_dataset_copy, canonical_json_text


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def replay_job(job_dir: str | Path, *, out_dir: str | Path | None = None, html: bool | None = None) -> dict[str, Any]:
    """Re-run a saved job from ``job.json`` + ``rules.json``.

    When ``out_dir`` is omitted the replay happens in a temporary directory and
    only the comparison result is returned. The original job artifacts are
    never modified.
    """

    job = Path(job_dir)
    manifest = _read_json(job / "manifest.json")
    request_path = job / "job.json"
    if not request_path.is_file():
        raise FileNotFoundError(
            f"{request_path} is missing; replay needs jobs created by geodataskills >= 0.11.0 "
            "(or pass through geodataskills apply again)."
        )
    request = _read_json(request_path)
    rules_path = job / "rules.json"
    if not rules_path.is_file():
        raise FileNotFoundError(f"{rules_path} is missing; cannot replay without the effective RuleProfile")
    rules = _read_json(rules_path)
    source = request.get("source")
    if isinstance(source, str):
        source_path = Path(source)
        if not source_path.exists():
            raise FileNotFoundError(f"source recorded in job.json no longer exists: {source_path}")
    expected = (manifest.get("output") or {}).get("content_sha256")

    def _run(target: Path) -> tuple[dict[str, Any], dict[str, Any]]:
        summary = apply_job(
            source,
            target,
            rules=rules,
            coordinate_system=request.get("coordinate_system"),
            dataset_id=request.get("dataset_id") or manifest.get("dataset_id"),
            output_mode=request.get("output_mode"),
            html=request.get("html", True) if html is None else html,
            rules_provided=request.get("rules_provided"),
        )
        new_manifest = _read_json(target / "manifest.json")
        return summary, new_manifest

    if out_dir is not None:
        target = Path(out_dir)
        summary, new_manifest = _run(target)
        actual = (new_manifest.get("output") or {}).get("content_sha256")
        return {
            "match": bool(expected) and expected == actual,
            "expected_content_sha256": expected,
            "actual_content_sha256": actual,
            "dataset_id": new_manifest.get("dataset_id"),
            "output_dir": str(target),
            "status": summary.get("status"),
            "objects": summary.get("objects"),
            "quality_gate": summary.get("quality_gate"),
        }

    with tempfile.TemporaryDirectory(prefix="geodataskills-replay-") as tmp:
        summary, new_manifest = _run(Path(tmp))
        actual = (new_manifest.get("output") or {}).get("content_sha256")
        return {
            "match": bool(expected) and expected == actual,
            "expected_content_sha256": expected,
            "actual_content_sha256": actual,
            "dataset_id": new_manifest.get("dataset_id"),
            "output_dir": None,
            "status": summary.get("status"),
            "objects": summary.get("objects"),
            "quality_gate": summary.get("quality_gate"),
        }


def _objects_by_key(dataset: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, obj in enumerate(dataset.get("objects") or []):
        if not isinstance(obj, dict):
            continue
        base = str(obj.get("id") if obj.get("id") is not None else f"<no-id-{index}>")
        key = base
        if key in result:
            key = f"{base}#{index}"
        result[key] = obj
    return result


def diff_datasets(left: dict[str, Any], right: dict[str, Any], *, limit: int = 50) -> dict[str, Any]:
    """Return an object-level diff of two exported datasets."""

    left = _reproducible_dataset_copy(left)
    right = _reproducible_dataset_copy(right)
    left_objs = _objects_by_key(left)
    right_objs = _objects_by_key(right)
    left_keys, right_keys = set(left_objs), set(right_objs)
    added = sorted(right_keys - left_keys)
    removed = sorted(left_keys - right_keys)
    changed: list[dict[str, Any]] = []
    for key in sorted(left_keys & right_keys):
        a, b = left_objs[key], right_objs[key]
        fields = sorted(
            field
            for field in set(a) | set(b)
            if canonical_json_text(a.get(field)) != canonical_json_text(b.get(field))
        )
        if fields:
            changed.append({"id": key, "fields": fields})

    metadata_changes: dict[str, Any] = {}
    for key in ("dataset_id", "schema_version", "statistics", "bounds", "time_range"):
        if canonical_json_text(left.get(key)) != canonical_json_text(right.get(key)):
            metadata_changes[key] = {"left": left.get(key), "right": right.get(key)}

    changed_all = [item["id"] for item in changed]
    return {
        "identical": not added and not removed and not changed and not metadata_changes,
        "counts": {
            "left_objects": len(left_objs),
            "right_objects": len(right_objs),
            "added": len(added),
            "removed": len(removed),
            "changed": len(changed),
        },
        "added_ids": added[:limit],
        "removed_ids": removed[:limit],
        "changed": changed[:limit],
        "changed_ids": changed_all[:limit],
        "metadata_changes": metadata_changes,
        "truncated": len(added) > limit or len(removed) > limit or len(changed) > limit,
    }


def diff_jobs(left_dir: str | Path, right_dir: str | Path, *, limit: int = 50) -> dict[str, Any]:
    left, right = Path(left_dir), Path(right_dir)
    left_manifest = _read_json(left / "manifest.json")
    right_manifest = _read_json(right / "manifest.json")
    left_dataset = _read_json(left / "dataset.json")
    right_dataset = _read_json(right / "dataset.json")
    return {
        "manifest": {
            "content_equal": (left_manifest.get("output") or {}).get("content_sha256")
            == (right_manifest.get("output") or {}).get("content_sha256"),
            "input_equal": (left_manifest.get("input") or {}).get("sha256")
            == (right_manifest.get("input") or {}).get("sha256"),
            "rules_equal": (left_manifest.get("rules") or {}).get("sha256")
            == (right_manifest.get("rules") or {}).get("sha256"),
            "left_content_sha256": (left_manifest.get("output") or {}).get("content_sha256"),
            "right_content_sha256": (right_manifest.get("output") or {}).get("content_sha256"),
        },
        "diff": diff_datasets(left_dataset, right_dataset, limit=limit),
    }
