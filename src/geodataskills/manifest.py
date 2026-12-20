# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Reproducibility manifests for GeoDatasSkills ingestion jobs.

A manifest records the SHA-256 of the source bytes, the effective rule profile,
the engine version and the canonical exported dataset content. Re-running the
same input with the same rules and engine version yields the same hashes
(except for the informational ``generated_at`` timestamp, and any random
``dataset_id`` when the caller did not pin one).
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .output import dataset_to_dict
from .rules import OutputRules, RuleProfile
from .versioning import (
    MANIFEST_SCHEMA_VERSION,
    MODEL_SCHEMA_VERSION,
    RULE_SCHEMA_VERSION,
    __version__,
)


def canonical_json_text(value: Any) -> str:
    """Stable JSON text: sorted keys, no insignificant whitespace."""

    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=_json_default)


def _json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (set, frozenset)):
        return sorted(value, key=str)
    if isinstance(value, tuple):
        return list(value)
    if hasattr(value, "__dataclass_fields__"):
        from dataclasses import asdict

        return asdict(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint_source(source: Any) -> dict[str, Any]:
    """Identify the input by content hash. Files are hashed as raw bytes."""

    if isinstance(source, (str, Path)):
        path = Path(source)
        if path.is_file():
            raw = path.read_bytes()
            return {"kind": "file", "name": path.name, "bytes": len(raw), "sha256": sha256_hex(raw)}
        encoded = str(source).encode("utf-8")
        return {"kind": "path", "name": str(source), "bytes": len(encoded), "sha256": sha256_hex(encoded)}
    payload = canonical_json_text(source).encode("utf-8")
    return {"kind": "inline", "bytes": len(payload), "sha256": sha256_hex(payload)}


def build_manifest(
    dataset: Any,
    *,
    source: Any,
    rules: RuleProfile | dict[str, Any] | None = None,
    output_rules: OutputRules | None = None,
    rules_provided: bool | None = None,
    output_path: str | Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Create an Ingest Manifest v1 dict for a finished dataset."""

    profile = rules if isinstance(rules, RuleProfile) else RuleProfile.from_dict(rules)
    out_rules = output_rules or OutputRules()
    content = dataset_to_dict(dataset, out_rules)
    content_sha = dataset_content_sha256(content)

    qualities = [obj.quality for obj in dataset.objects]
    invalid_objects = sum(1 for quality in qualities if quality is not None and not quality.valid)
    warnings = sum(len(quality.warnings) for quality in qualities if quality is not None)

    timestamp = generated_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_SCHEMA_VERSION,
        "engine": {"name": "geodataskills", "version": __version__},
        "generated_at": timestamp,
        "dataset_id": dataset.dataset_id,
        "schema_version": dataset.schema_version or MODEL_SCHEMA_VERSION,
        "rule_schema_version": profile.schema_version or RULE_SCHEMA_VERSION,
        "input": fingerprint_source(source),
        "rules": {
            "sha256": sha256_hex(canonical_json_text(profile.to_dict()).encode("utf-8")),
            "provided": bool(rules_provided) if rules_provided is not None else rules is not None,
        },
        "output": {
            "content_sha256": content_sha,
            "objects": len(dataset.objects),
            "invalid_objects": invalid_objects,
            "warnings": warnings,
        },
    }
    if output_path is not None:
        manifest["output"]["path"] = str(output_path)
    gate = getattr(getattr(dataset, "report", None), "quality_gate", None)
    if gate is not None:
        manifest["output"]["quality_gate"] = gate
    return manifest


def _reproducible_dataset_copy(dataset_dict: dict[str, Any]) -> dict[str, Any]:
    """Copy the export without volatile ingest wall-clock metadata.

    ``source.imported_at`` changes on every ingest even when input, rules and
    dataset_id are identical, so it is excluded from the content hash (and from
    manifest verification) to keep ingest results reproducible.
    """

    payload = copy.deepcopy(dataset_dict)
    objects = payload.get("objects")
    if isinstance(objects, list):
        for obj in objects:
            if not isinstance(obj, dict):
                continue
            source = obj.get("source")
            if isinstance(source, dict):
                source.pop("imported_at", None)
    return payload


def dataset_content_sha256(dataset_dict: dict[str, Any]) -> str:
    return sha256_hex(canonical_json_text(_reproducible_dataset_copy(dataset_dict)).encode("utf-8"))


def verify_manifest(manifest: dict[str, Any], dataset_dict: dict[str, Any]) -> dict[str, Any]:
    """Compare a manifest's output content hash against the dataset content."""

    expected = (manifest.get("output") or {}).get("content_sha256")
    actual = dataset_content_sha256(dataset_dict)
    return {"valid": bool(expected) and expected == actual, "expected": expected, "actual": actual}


def write_manifest(manifest: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return target
