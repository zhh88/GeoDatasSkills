# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Bounded-memory apply for large CSV/TSV files.

The standard ``apply_job`` materializes every record and object in memory. This
module streams rows one by one, writes canonical objects to ``objects.ndjson``
and assembles a standard-shape ``dataset.json`` (objects inline) without ever
holding the object list in memory. The resulting content hash is identical to
the regular pipeline for the same input/rules/dataset_id (imported_at is
omitted, which the reproducible hash ignores anyway).

Scope (documented in docs/P0_UPGRADE.md):
- CSV / TSV tabular sources only;
- per-row rules (fields/defaults/filters/unit_conversions/attribute rules)
  and optional CRS transform are supported;
- ``modality_bindings``, debug output and HTML report are not supported in the
  streaming path yet; use the regular ``apply`` for those.

The stream is intentionally bounded: only the first 2000 rows are profiled for
schema/mapping, report events are capped at 500, and object JSON is spooled to
disk. Memory still grows with the number of distinct object IDs because the
quality gate checks duplicate IDs (documented limitation).
"""

from __future__ import annotations

import csv
import hashlib
import json
import time
import uuid
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contracts import validate_dataset_dict  # re-export-friendly import for callers
from .crs import build_transformer, transform_object
from .fields import infer_field_mapping
from .gate import evaluate_quality_gate_metrics
from .geometry import clean_coordinates  # noqa: F401  (kept for API symmetry)
from .manifest import canonical_json_text, fingerprint_source, sha256_hex, write_manifest
from .models import (
    DataSourceMeta,
    DatasetBounds,
    DatasetStatistics,
    DatasetTimeRange,
    TransformEvent,
    TransformReport,
    UnifiedSpatialObject,
)
from .normalize import (
    active_lineage_transforms,
    apply_field_rules,
    compute_bbox_from_coordinates,
    normalize_record,
    schema_to_dict,
)
from .output import _jsonify, drop_empty, object_to_dict
from .rules import RuleProfile
from .schema import profile_records
from .streaming import stream_csv_sample
from .versioning import MANIFEST_SCHEMA_VERSION, MODEL_SCHEMA_VERSION, RULE_SCHEMA_VERSION, __version__

EVENT_CAP = 500
STREAM_FORMAT = "geodataskills.stream-dataset"
STREAM_FORMAT_VERSION = "1.0"


class BoundedEvents(list):
    """List-compatible event sink that caps retained events and counts drops."""

    def __init__(self, maxlen: int = EVENT_CAP) -> None:
        super().__init__()
        self.maxlen = maxlen
        self.dropped = 0

    def append(self, item: Any) -> None:  # type: ignore[override]
        if len(self) < self.maxlen:
            super().append(item)
        else:
            self.dropped += 1

    def extend(self, items: Any) -> None:  # type: ignore[override]
        for item in items:
            self.append(item)

    def finalize(self) -> list[TransformEvent]:
        result = list(self)
        if self.dropped:
            result.append(
                TransformEvent(
                    level="warning",
                    code="events_truncated",
                    message=f"{self.dropped} additional report events were omitted; counters remain complete.",
                )
            )
        return result


def _write_canonical_dataset(
    target: Path,
    top: dict[str, Any],
    objects_ndjson: Path,
    object_count: int,
) -> str:
    """Stream-write canonical dataset JSON and return its SHA-256.

    Objects are already canonical JSON lines on disk. Top-level keys are emitted
    in sorted order, matching ``manifest.canonical_json_text`` byte-for-byte so
    the hash equals ``dataset_content_sha256(json.load(dataset.json))``.
    """

    keys = sorted(set(top) | {"objects"})
    hasher = hashlib.sha256()
    with target.open("wb") as out, objects_ndjson.open("rb") as spool:
        def emit(data: bytes) -> None:
            out.write(data)
            hasher.update(data)

        emit(b"{")
        first_key = True
        for key in keys:
            if not first_key:
                emit(b",")
            first_key = False
            emit(json.dumps(key, ensure_ascii=False).encode("utf-8") + b":")
            if key == "objects":
                emit(b"[")
                first = True
                for raw_line in spool:
                    line = raw_line.rstrip(b"\r\n")
                    if not line:
                        continue
                    if not first:
                        emit(b",")
                    first = False
                    emit(line)
                emit(b"]")
            else:
                emit(canonical_json_text(top[key]).encode("utf-8"))
        emit(b"}")
    return hasher.hexdigest()


def _time_values(obj: UnifiedSpatialObject) -> list[int]:
    if obj.time is None:
        return []
    values: list[int] = []
    if obj.time.timestamp is not None:
        values.append(obj.time.timestamp)
    if obj.time.start is not None:
        values.append(obj.time.start)
    if obj.time.end is not None:
        values.append(obj.time.end)
    if obj.time.timestamps:
        values.extend(obj.time.timestamps)
    return values


def stream_apply_csv(
    source: str | Path,
    out_dir: str | Path,
    *,
    rules: RuleProfile | dict[str, Any] | None = None,
    coordinate_system: str | None = None,
    dataset_id: str | None = None,
    output_mode: str | None = None,
    rules_provided: bool | None = None,
) -> dict[str, Any]:
    """Stream one CSV/TSV file into a job directory (bounded memory)."""

    source_path = Path(source)
    sample = stream_csv_sample(source_path)
    if sample is None:
        raise ValueError("stream_apply_csv supports only existing .csv/.tsv files")
    if isinstance(rules, RuleProfile):
        profile = rules
        raw_rules: dict[str, Any] | None = rules.to_dict()
    elif isinstance(rules, dict):
        raw_rules = dict(rules)
        profile = RuleProfile.from_dict(raw_rules)
    else:
        raw_rules = None
        profile = RuleProfile()
    if output_mode:
        profile.output.mode = output_mode
    if profile.output.mode == "debug":
        raise NotImplementedError("streaming output does not support output.mode='debug'; use apply")
    if profile.modality_bindings:
        raise NotImplementedError(
            "streaming output does not support rules.modality_bindings (cross-object join); use regular apply"
        )
    output = profile.output
    imported_at = int(time.time() * 1000)
    effective_cs = coordinate_system or profile.crs.source
    source_meta = DataSourceMeta(
        source_id=dataset_id or str(uuid.uuid4()),
        source_type=sample["source_type"],
        original_name=sample["original_name"],
        coordinate_system=effective_cs,
        imported_at=imported_at,
    )

    records = sample["records"]
    profile_obj = profile_records(records)
    schema = schema_to_dict(profile_obj)
    schema["total_records"] = sample["record_count"]
    mapping = infer_field_mapping(records)
    mapping, decisions = apply_field_rules(mapping, profile)
    report = TransformReport(
        input_count=sample["record_count"],
        schema=schema,
        field_decisions=decisions,
        events=BoundedEvents(EVENT_CAP),
    )
    base_transforms = active_lineage_transforms(profile, "point")
    target_crs = profile.crs.target
    transformer = None
    if target_crs:
        source_crs = profile.crs.source or effective_cs
        transformer = build_transformer(source_crs, target_crs, always_xy=profile.crs.always_xy)

    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    objects_path = target / "objects.ndjson"
    dataset_path = target / "dataset.json"
    rules_path = target / "rules.json"
    manifest_path = target / "manifest.json"
    stream_path = target / "stream.json"

    object_count = invalid_count = warning_count = modality_count = quality_repaired = transformed = 0
    geometry_types: Counter[str] = Counter()
    source_types: Counter[str] = Counter()
    ids_seen: set[str] = set()
    duplicate_ids: set[str] = set()
    crs_labels: set[str] = set()
    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")
    have_bbox = False
    time_min: int | None = None
    time_max: int | None = None

    delimiter = "\t" if sample["source_type"] == "tsv" else ","
    with source_path.open("r", encoding="utf-8-sig", newline="") as handle, objects_path.open("wb") as spool:
        reader = csv.DictReader(handle, delimiter=delimiter)
        for index, row in enumerate(reader):
            obj = normalize_record(index, row, source_meta, mapping, profile, report, base_transforms)
            if obj is None:
                continue
            if transformer is not None:
                if transform_object(obj, transformer, target_crs):
                    transformed += 1
            obj_dict = object_to_dict(obj, output)
            source_dict = obj_dict.get("source")
            if isinstance(source_dict, dict):
                source_dict.pop("imported_at", None)
            line = canonical_json_text(obj_dict).encode("utf-8")
            spool.write(line + b"\n")

            object_count += 1
            geometry_types[obj.geometry.type] += 1
            source_types[obj.source.source_type] += 1
            if obj.quality is not None and not obj.quality.valid:
                invalid_count += 1
            if obj.quality is not None:
                warning_count += len(obj.quality.warnings)
                if obj.quality.warnings and obj.quality.valid:
                    quality_repaired += 1
            modality_count += len(obj.modality)
            if obj.id in ids_seen:
                duplicate_ids.add(obj.id)
            else:
                ids_seen.add(obj.id)
            if obj.geometry.spatial_ref:
                crs_labels.add(str(obj.geometry.spatial_ref))
            bbox = obj.geometry.bbox or compute_bbox_from_coordinates(obj.geometry.coordinates)
            if bbox is not None:
                have_bbox = True
                min_x, min_y = min(min_x, bbox[0]), min(min_y, bbox[1])
                max_x, max_y = max(max_x, bbox[2]), max(max_y, bbox[3])
            for value in _time_values(obj):
                time_min = value if time_min is None else min(time_min, value)
                time_max = value if time_max is None else max(time_max, value)

    if target_crs:
        source_crs = profile.crs.source or effective_cs
        report.events.append(
            TransformEvent(
                level="info",
                code="crs_transformed",
                message=f"Transformed {transformed} geometry(ies) from {source_crs} to {target_crs} (always_xy={profile.crs.always_xy}).",
            )
        )
    dropped_events = int(getattr(report.events, "dropped", 0))
    report.events = report.events.finalize()
    report.output_count = object_count
    report.invalid_count = invalid_count
    report.repaired_count += quality_repaired
    gate = evaluate_quality_gate_metrics(
        {
            "object_count": object_count,
            "invalid_count": invalid_count,
            "invalid_ratio": round(invalid_count / object_count, 6) if object_count else 0.0,
            "warning_count": warning_count,
            "duplicate_ids": sorted(duplicate_ids),
            "crs_labels": sorted(crs_labels),
        },
        profile.quality_gate,
    )
    report.quality_gate = gate

    bounds = DatasetBounds(min_x=min_x, min_y=min_y, max_x=max_x, max_y=max_y) if have_bbox else None
    time_range = DatasetTimeRange(start=time_min, end=time_max) if time_min is not None and time_max is not None else None
    statistics = DatasetStatistics(
        object_count=object_count,
        input_count=report.input_count,
        filtered_count=report.filtered_count,
        repaired_count=report.repaired_count,
        geometry_types=dict(geometry_types),
        source_types=dict(source_types),
        invalid_count=invalid_count,
    )
    field_map = {
        decision.role: {"field": decision.field, "source": decision.source, "confidence": decision.confidence}
        for decision in report.field_decisions
        if decision.role
    }
    summary = {
        "object_count": object_count,
        "input_count": statistics.input_count,
        "filtered_count": statistics.filtered_count,
        "invalid_count": invalid_count,
        "repaired_count": report.repaired_count,
        "modality_count": modality_count,
        "quality_warning_count": warning_count,
        "field_map": field_map if output.include_report else {},
    }
    report_dict = _jsonify(asdict(report))
    top: dict[str, Any] = {
        "dataset_id": source_meta.source_id,
        "schema_version": MODEL_SCHEMA_VERSION,
    }
    if bounds is not None:
        top["bounds"] = _jsonify(asdict(bounds))
    if time_range is not None:
        top["time_range"] = _jsonify(asdict(time_range))
    if output.include_report:
        top["report"] = report_dict
    top["statistics"] = _jsonify(asdict(statistics))
    if output.summary:
        top["summary"] = _jsonify(summary)
    if output.drop_empty:
        top = drop_empty(top)

    content_sha = _write_canonical_dataset(dataset_path, top, objects_path, object_count)
    rules_path.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    manifest = {
        "manifest_version": MANIFEST_SCHEMA_VERSION,
        "engine": {"name": "geodataskills", "version": __version__},
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "dataset_id": source_meta.source_id,
        "schema_version": MODEL_SCHEMA_VERSION,
        "rule_schema_version": profile.schema_version or RULE_SCHEMA_VERSION,
        "input": fingerprint_source(source_path),
        "rules": {
            "sha256": sha256_hex(canonical_json_text(profile.to_dict()).encode("utf-8")),
            "provided": bool(rules_provided) if rules_provided is not None else raw_rules is not None,
        },
        "output": {
            "content_sha256": content_sha,
            "objects": object_count,
            "invalid_objects": invalid_count,
            "warnings": warning_count,
            "path": str(dataset_path),
            "quality_gate": gate,
        },
    }
    write_manifest(manifest, manifest_path)

    stream_meta = {
        "format": STREAM_FORMAT,
        "format_version": STREAM_FORMAT_VERSION,
        "dataset_id": source_meta.source_id,
        "schema_version": MODEL_SCHEMA_VERSION,
        "object_count": object_count,
        "objects_file": objects_path.name,
        "content_sha256": content_sha,
        "byte_size": dataset_path.stat().st_size,
        "quality_gate": gate,
    }
    stream_path.write_text(json.dumps(stream_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    status = "gate_failed" if gate["enforced"] and not gate["passed"] else "ok"
    return {
        "status": status,
        "job_dir": str(target),
        "artifacts": {
            "dataset": str(dataset_path),
            "objects": str(objects_path),
            "rules": str(rules_path),
            "manifest": str(manifest_path),
            "stream": str(stream_path),
        },
        "dataset_id": source_meta.source_id,
        "objects": object_count,
        "invalid_objects": invalid_count,
        "quality_warnings": warning_count,
        "quality_gate": gate,
        "streamed": True,
        "report_events_truncated": dropped_events,
    }
