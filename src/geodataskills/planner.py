# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Deterministic inspection and rule-proposal helpers for agent orchestration.

These helpers never call an LLM. They produce bounded, evidence-backed summaries
of a source and a draft RuleProfile that a DSH agent (or a human) can review
before the deterministic engine runs.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .coordinates import coordinate_warnings
from .fields import FIELD_ALIASES, FieldMapping, alias_substring_match, infer_field_mapping
from .normalize import coerce_records, schema_to_dict
from .parsers import geojson_features, load_source
from .rules import RuleProfile
from .schema import flatten_records, profile_records
from .streaming import stream_csv_sample

ROLE_TO_ATTR: dict[str, str] = {
    "id": "id_field",
    "x": "x_field",
    "y": "y_field",
    "z": "z_field",
    "time": "time_field",
    "value": "value_field",
    "type": "type_field",
    "image": "image_field",
    "video": "video_field",
    "text": "text_field",
}
ROLES = list(ROLE_TO_ATTR)
METADATA_ONLY_TYPES = {
    "cityjson",
    "3d-tiles",
    "gltf",
}
# Source types with a deep adapter (their payload decides converted vs metadata-only).
ADAPTER_SOURCE_TYPES = {"geopackage", "geotiff", "point-cloud", "shapefile", "kml"}
# These source types carry geometry themselves; x/y attribute fields are optional.
GEOMETRY_NATIVE_TYPES = {
    "geojson",
    "wkt",
    "gpx",
    "trajectory",
    "geopackage",
    "geotiff",
    "point-cloud",
    "shapefile",
    "kml",
}


def _adapter_info(data: Any) -> dict[str, Any] | None:
    if not isinstance(data, dict) or data.get("adapter_status") not in {"converted", "metadata-only"}:
        return None
    objects = data.get("objects") if isinstance(data.get("objects"), list) else []
    crs = sorted(
        {
            str((item.get("geometry") or {}).get("spatial_ref"))
            for item in objects
            if isinstance(item, dict) and (item.get("geometry") or {}).get("spatial_ref")
        }
    )
    geometry_types = Counter(
        str((item.get("geometry") or {}).get("type") or "unknown") for item in objects if isinstance(item, dict)
    )
    return {
        "adapter_status": data.get("adapter_status"),
        "object_count": len(objects),
        "crs": crs,
        "geometry_types": dict(geometry_types),
    }


def _to_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _truncate(value: Any, limit: int = 120) -> Any:
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + "…"
    return value


def _bounded_rows(records: list[dict[str, Any]], sample_size: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in records[: max(0, sample_size)]:
        rows.append({key: _truncate(value) for key, value in list(row.items())[:40]})
    return rows


def _tabular_records(source_type: str, data: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    extra: dict[str, Any] = {}
    if source_type in {"csv", "tsv", "json", "api"}:
        records = coerce_records(data)
        records, nested = flatten_records(records)
        extra["nested_detected"] = nested
        return records, extra
    if source_type == "geojson":
        features = geojson_features(data)
        raw = [dict(feature.get("properties") or {}) for feature in features]
        records, nested = flatten_records(raw)
        extra["nested_detected"] = nested
        extra["geometry_types"] = dict(Counter(str((feature.get("geometry") or {}).get("type") or "unknown") for feature in features))
        return records, extra
    if source_type in {"trajectory", "gpx"}:
        points = data.get("points", []) if isinstance(data, dict) else []
        records = [item for item in points if isinstance(item, dict)]
        extra["geometry_types"] = {"trajectory": 1} if records else {}
        return records, extra
    if source_type == "sensor-series":
        series = data.get("series", []) if isinstance(data, dict) else []
        records = [item for item in series if isinstance(item, dict)]
        return records, {"series_count": len(records)}
    if source_type == "text":
        return [{"content": str(data.get("content") or "")}] if isinstance(data, dict) else [], extra
    return [], extra


def _candidate_fields(records: list[dict[str, Any]], role: str, *, limit: int = 3) -> list[dict[str, Any]]:
    fields = sorted({key for row in records for key in row})
    aliases = [alias.lower() for alias in FIELD_ALIASES.get(role, [])]
    scored: list[dict[str, Any]] = []
    for field in fields:
        name = field.lower()
        short = name.rsplit(".", 1)[-1]
        match: tuple[float, str] | None = None
        for alias in aliases:
            if name == alias or short == alias:
                match = (0.95, f"exact alias '{alias}'")
                break
            if alias_substring_match(name, alias):
                if match is None or match[0] < 0.75:
                    match = (0.75, f"alias substring '{alias}'")
        values = [row.get(field) for row in records if row.get(field) not in (None, "")]
        numbers = [_to_number(value) for value in values]
        numeric = [value for value in numbers if value is not None]
        if role in {"x", "y"} and numeric and len(numeric) >= max(1, int(len(values) * 0.9)):
            low, high = (-180.0, 180.0) if role == "x" else (-90.0, 90.0)
            if all(low <= value <= high for value in numeric):
                if match is None or match[0] < 0.45:
                    match = (0.45, f"numeric values within {low:g}..{high:g} (heuristic)")
        if role == "time" and values and all(
            isinstance(value, str) and any(mark in value for mark in ("-", "/", ":", "T")) and len(value) >= 6
            for value in values[:20]
        ):
            if match is None or match[0] < 0.55:
                match = (0.55, "date/time-like string values (heuristic)")
        if match is not None:
            scored.append({"field": field, "confidence": match[0], "evidence": match[1]})
    scored.sort(key=lambda item: (-item["confidence"], item["field"]))
    return scored[:limit]


def _mapping_evidence(mapping: FieldMapping, candidates: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    plan: list[dict[str, Any]] = []
    for role in ROLES:
        field = getattr(mapping, ROLE_TO_ATTR[role])
        entry = {"role": role, "field": field, "confidence": 0.0, "evidence": "not found"}
        if field:
            found = next((item for item in candidates.get(role, []) if item["field"] == field), None)
            if found:
                entry["confidence"] = found["confidence"]
                entry["evidence"] = found["evidence"]
            else:
                entry["confidence"] = 0.6
                entry["evidence"] = "inferred by engine heuristic"
        plan.append(entry)
    return plan


def _sample_coordinate_warnings(records: list[dict[str, Any]], mapping: FieldMapping) -> list[str]:
    codes: Counter[str] = Counter()
    if not mapping.x_field or not mapping.y_field:
        return []
    for row in records[:50]:
        x = _to_number(row.get(mapping.x_field))
        y = _to_number(row.get(mapping.y_field))
        for warning in coordinate_warnings(x, y, expected="auto"):
            codes[warning] += 1
    return [f"{code} (x{count})" for code, count in codes.items()]


def _load_planning_source(source: Any) -> tuple[str, Any, str | None, list[dict[str, Any]], dict[str, Any], dict[str, Any] | None]:
    """Load one source for inspect/plan, streaming large CSV/TSV files.

    For CSV/TSV files only the first ``DEFAULT_ANALYZE_LIMIT`` rows are kept in
    memory; the total row count is still scanned incrementally. Other formats
    keep their existing loaders.
    """

    if isinstance(source, (str, Path)):
        streamed = stream_csv_sample(source)
        if streamed is not None:
            extra = {
                "nested_detected": False,
                "streamed": True,
                "total_records": streamed["record_count"],
                "analyzed_records": streamed["analyzed_records"],
                "sampled": streamed["sampled"],
                "scan_truncated": streamed["scan_truncated"],
            }
            return streamed["source_type"], None, streamed["original_name"], streamed["records"], extra, None

    source_type, data, original_name = load_source(source)
    records, extra = _tabular_records(source_type, data)
    extra.setdefault("streamed", False)
    extra["analyzed_records"] = len(records)
    extra.setdefault("sampled", False)
    extra.setdefault("scan_truncated", False)
    return source_type, data, original_name, records, extra, _adapter_info(data)


def inspect_source(source: Any, *, sample_size: int = 3, coordinate_system: str | None = None) -> dict[str, Any]:
    """Return a bounded, JSON-serialisable inspection report for one source."""

    source_type, data, original_name, records, extra, adapter = _load_planning_source(source)
    adapter_converted = bool(adapter and adapter["adapter_status"] == "converted")
    metadata_only = source_type in METADATA_ONLY_TYPES or bool(adapter and adapter["adapter_status"] == "metadata-only")
    mapping = infer_field_mapping(records) if records else FieldMapping()
    candidates = {role: _candidate_fields(records, role) for role in ROLES} if records else {}
    schema = schema_to_dict(profile_records(records)) if records else None
    if schema is not None and extra.get("streamed"):
        schema["total_records"] = extra.get("total_records", schema.get("total_records"))
    warnings: list[str] = []
    if metadata_only:
        warnings.append(
            f"{source_type} is currently registered as metadata-only; deep conversion needs a dedicated adapter."
        )
    elif not records and not adapter_converted:
        warnings.append("No tabular records could be extracted from this source.")
    if records and (not mapping.x_field or not mapping.y_field) and source_type not in GEOMETRY_NATIVE_TYPES:
        warnings.append("Coordinate fields could not be identified; specify rules.fields.x / rules.fields.y explicitly.")
    warnings.extend(_sample_coordinate_warnings(records, mapping))
    known_crs = coordinate_system or (adapter.get("crs") if adapter else None)
    if (records or adapter_converted) and not known_crs:
        warnings.append("coordinate_system not specified; the output carries no CRS label and no reprojection is performed.")
    for entry in _mapping_evidence(mapping, candidates):
        if entry["role"] in {"x", "y"} and entry["field"] and entry["confidence"] < 0.7 and source_type not in GEOMETRY_NATIVE_TYPES:
            warnings.append(
                f"{entry['role']} field '{entry['field']}' was inferred by numeric range only; confirm it with the user."
            )

    return {
        "inspect_version": "1.0",
        "source_type": source_type,
        "original_name": original_name,
        "coordinate_system": coordinate_system,
        "record_count": (
            extra.get("total_records")
            if extra.get("streamed")
            else (len(records) if records else (adapter["object_count"] if adapter_converted else 0))
        ),
        "streamed": bool(extra.get("streamed")),
        "analyzed_records": extra.get("analyzed_records", len(records)),
        "sampled": bool(extra.get("sampled")),
        "nested_detected": bool(extra.get("nested_detected", False)),
        "metadata_only": metadata_only,
        "adapter": adapter,
        "geometry_types": extra.get("geometry_types") or (adapter.get("geometry_types") if adapter_converted else None),
        "schema": schema,
        "inferred_mapping": {role: getattr(mapping, ROLE_TO_ATTR[role]) for role in ROLES},
        "mapping_evidence": _mapping_evidence(mapping, candidates),
        "candidate_fields": {role: items for role, items in candidates.items() if items},
        "sample_rows": _bounded_rows(records, sample_size),
        "warnings": warnings,
    }


def plan_rules(
    source: Any,
    *,
    rules: RuleProfile | dict[str, Any] | None = None,
    coordinate_system: str | None = None,
    sample_size: int = 3,
) -> dict[str, Any]:
    """Propose a reviewable RuleProfile draft with per-role evidence."""

    source_type, data, original_name, records, extra, adapter = _load_planning_source(source)
    adapter_converted = bool(adapter and adapter["adapter_status"] == "converted")
    metadata_only = source_type in METADATA_ONLY_TYPES or bool(adapter and adapter["adapter_status"] == "metadata-only")
    adapter_crs = adapter.get("crs", []) if adapter_converted else []
    inferred = infer_field_mapping(records) if records else FieldMapping()
    raw_rules: dict[str, Any] = {}
    if isinstance(rules, RuleProfile):
        profile = rules
        raw_rules = rules.to_dict()
    elif isinstance(rules, dict):
        raw_rules = dict(rules)
        profile = RuleProfile.from_dict(raw_rules)
    else:
        profile = RuleProfile()

    candidates = {role: _candidate_fields(records, role) for role in ROLES} if records else {}
    field_plan: list[dict[str, Any]] = []
    draft_fields: dict[str, str] = {}
    for role in ROLES:
        explicit = profile.fields.get(role)
        if explicit:
            field = explicit
            confidence = 1.0
            evidence = "explicit rule"
            source_flag = "rule"
        else:
            field = getattr(inferred, ROLE_TO_ATTR[role])
            source_flag = "inferred" if field else "missing"
            confidence = 0.0
            evidence = "not found"
            if field:
                found = next((item for item in candidates.get(role, []) if item["field"] == field), None)
                if found:
                    confidence, evidence = found["confidence"], found["evidence"]
                else:
                    confidence, evidence = 0.6, "inferred by engine heuristic"
        if field:
            draft_fields[role] = field
        field_plan.append(
            {
                "role": role,
                "field": field,
                "source": source_flag,
                "confidence": confidence,
                "evidence": evidence,
            }
        )

    draft: dict[str, Any] = dict(raw_rules)
    draft["schema_version"] = profile.schema_version
    draft["fields"] = draft_fields

    needs_confirmation: list[dict[str, Any]] = []
    if source_type not in GEOMETRY_NATIVE_TYPES and (not draft_fields.get("x") or not draft_fields.get("y")):
        needs_confirmation.append(
            {"topic": "coordinates", "reason": "x/y fields could not be identified; specify fields.x and fields.y."}
        )
    for role in ("x", "y"):
        if source_type in GEOMETRY_NATIVE_TYPES:
            continue
        entry = next((item for item in field_plan if item["role"] == role), None)
        if entry and entry["field"] and entry["confidence"] < 0.7:
            needs_confirmation.append(
                {
                    "topic": f"field:{role}",
                    "reason": f"'{entry['field']}' was selected with low confidence ({entry['confidence']}): {entry['evidence']}",
                    "candidates": candidates.get(role, []),
                }
            )
    if coordinate_system is None and not adapter_crs:
        needs_confirmation.append(
            {
                "topic": "crs",
                "reason": "coordinate_system not specified. The engine does not reproject by default; confirm the source CRS (e.g. EPSG:4326) before using the result in 3D rendering.",
            }
        )

    if not raw_rules.get("validation"):
        required = [role for role in ("x", "y") if draft_fields.get(role)]
        if required:
            draft["validation"] = {
                "required": required,
                "missing_policy": "invalid",
                "coordinate_range": "auto",
                "allow_invalid": True,
            }

    assumptions = []
    if draft_fields.get("x") or draft_fields.get("y"):
        assumptions.append("Coordinate fields are proposed from the inspected sample; confirm with the data owner.")
    assumptions.append("No unit conversion, defaults or filtering were added automatically.")

    warnings: list[str] = []
    if metadata_only:
        warnings.append(f"{source_type} is metadata-only today; this plan cannot deep-convert it.")
    if coordinate_system is None and not adapter_crs:
        warnings.append("CRS label is unset; no coordinate transformation is performed.")
    if records:
        warnings.extend(_sample_coordinate_warnings(records, inferred))
    if adapter_converted:
        assumptions.append("A deep adapter will read geometry and attributes directly from this file.")

    return {
        "plan_version": "1.0",
        "source_type": source_type,
        "original_name": original_name,
        "coordinate_system": coordinate_system,
        "adapter": adapter,
        "draft_rules": draft,
        "field_plan": field_plan,
        "needs_confirmation": needs_confirmation,
        "warnings": warnings,
        "assumptions": assumptions,
        "geometry_types": extra.get("geometry_types") or (adapter.get("geometry_types") if adapter_converted else None),
        "streamed": bool(extra.get("streamed")),
        "analyzed_records": extra.get("analyzed_records", len(records)),
        "sampled": bool(extra.get("sampled")),
        "sample_rows": _bounded_rows(records, sample_size),
    }
