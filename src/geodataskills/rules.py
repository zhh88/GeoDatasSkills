# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from .errors import RuleValidationError
from .versioning import RULE_SCHEMA_VERSION, check_schema_version


FilterOp = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "exists", "missing"]
MissingPolicy = Literal["invalid", "drop", "default", "keep"]
OutputMode = Literal["compact", "standard", "full", "debug"]
BindMethod = Literal["id", "nearest"]


@dataclass(slots=True)
class FilterRule:
    field: str
    op: FilterOp
    value: Any = None


@dataclass(slots=True)
class ValidationRules:
    required: list[str] = field(default_factory=list)
    missing_policy: MissingPolicy = "invalid"
    coordinate_range: Literal["auto", "lnglat", "cartesian"] = "auto"
    allow_invalid: bool = True


@dataclass(slots=True)
class OutputRules:
    mode: OutputMode = "standard"
    drop_empty: bool = True
    include_report: bool = True
    include_raw_attributes: bool = True
    summary: bool = True


@dataclass(slots=True)
class QualityGateRules:
    """Thresholds evaluated after normalization.

    A ``None`` threshold is not enforced. ``require_unique_ids`` is always
    meaningful (and defaults to on); set ``fail_on_violation`` to make a
    violation fail the CLI apply with exit code 2 / job status
    ``gate_failed``. Artifacts are still written so the caller can inspect the
    offending objects.
    """

    max_invalid_ratio: float | None = None
    max_warning_count: int | None = None
    require_unique_ids: bool = True
    fail_on_violation: bool = False


@dataclass(slots=True)
class UnitConversionRule:
    field: str
    from_unit: str
    to_unit: str


@dataclass(slots=True)
class GeometryRules:
    close_polygons: bool = True
    remove_duplicate_points: bool = True
    sort_trajectory_by_time: bool = True


@dataclass(slots=True)
class CrsRules:
    """Optional coordinate reference transformation.

    ``source`` defaults to the ingest ``coordinate_system`` label. When
    ``target`` is set, geometries are transformed with pyproj (optional extra).
    """

    source: str | None = None
    target: str | None = None
    always_xy: bool = True


@dataclass(slots=True)
class ModalityBindingRule:
    source: str
    method: BindMethod = "id"
    object_id_field: str = "id"
    modality_id_field: str = "object_id"
    x_field: str | None = None
    y_field: str | None = None
    modality_type_field: str | None = None
    uri_field: str | None = None
    content_field: str | None = None
    time_field: str | None = None
    max_distance: float | None = None


@dataclass(slots=True)
class RuleProfile:
    fields: dict[str, str] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)
    filters: list[FilterRule] = field(default_factory=list)
    unit_conversions: list[UnitConversionRule] = field(default_factory=list)
    attribute_include: list[str] = field(default_factory=list)
    attribute_exclude: list[str] = field(default_factory=list)
    geometry: GeometryRules = field(default_factory=GeometryRules)
    crs: CrsRules = field(default_factory=CrsRules)
    modality_bindings: list[ModalityBindingRule] = field(default_factory=list)
    validation: ValidationRules = field(default_factory=ValidationRules)
    output: OutputRules = field(default_factory=OutputRules)
    quality_gate: QualityGateRules = field(default_factory=QualityGateRules)
    schema_version: str = RULE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-ready dict, including all effective defaults."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "RuleProfile":
        if not raw:
            return cls()
        if not isinstance(raw, dict):
            raise ValueError("RuleProfile must be a JSON object")
        from .contracts import validate_rule_profile_dict

        errors = validate_rule_profile_dict(raw)
        if errors:
            preview = "; ".join(f"{item['path']}: {item['message']}" for item in errors[:5])
            suffix = f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""
            raise RuleValidationError(f"Invalid RuleProfile: {preview}{suffix}", errors)
        schema_version = check_schema_version(raw.get("schema_version"), RULE_SCHEMA_VERSION, "RuleProfile")
        filters = [
            FilterRule(field=item["field"], op=item.get("op", "eq"), value=item.get("value"))
            for item in raw.get("filters", [])
        ]
        modality_bindings = [
            ModalityBindingRule(
                source=item["source"],
                method=item.get("method", "id"),
                object_id_field=item.get("object_id_field", "id"),
                modality_id_field=item.get("modality_id_field", "object_id"),
                x_field=item.get("x_field"),
                y_field=item.get("y_field"),
                modality_type_field=item.get("modality_type_field"),
                uri_field=item.get("uri_field"),
                content_field=item.get("content_field"),
                time_field=item.get("time_field"),
                max_distance=item.get("max_distance"),
            )
            for item in raw.get("modality_bindings", [])
        ]
        unit_conversions = [
            UnitConversionRule(field=item["field"], from_unit=item["from_unit"], to_unit=item["to_unit"])
            for item in raw.get("unit_conversions", [])
        ]
        geometry_raw = raw.get("geometry", {})
        crs_raw = raw.get("crs", {}) or {}
        validation_raw = raw.get("validation", {})
        output_raw = raw.get("output", {})
        quality_gate_raw = raw.get("quality_gate", {}) or {}
        return cls(
            fields=dict(raw.get("fields", {})),
            defaults=dict(raw.get("defaults", {})),
            filters=filters,
            unit_conversions=unit_conversions,
            attribute_include=list(raw.get("attribute_include", [])),
            attribute_exclude=list(raw.get("attribute_exclude", [])),
            geometry=GeometryRules(
                close_polygons=geometry_raw.get("close_polygons", True),
                remove_duplicate_points=geometry_raw.get("remove_duplicate_points", True),
                sort_trajectory_by_time=geometry_raw.get("sort_trajectory_by_time", True),
            ),
            modality_bindings=modality_bindings,
            validation=ValidationRules(
                required=list(validation_raw.get("required", [])),
                missing_policy=validation_raw.get("missing_policy", "invalid"),
                coordinate_range=validation_raw.get("coordinate_range", "auto"),
                allow_invalid=validation_raw.get("allow_invalid", True),
            ),
            output=OutputRules(
                mode=output_raw.get("mode", "standard"),
                drop_empty=output_raw.get("drop_empty", True),
                include_report=output_raw.get("include_report", True),
                include_raw_attributes=output_raw.get("include_raw_attributes", True),
                summary=output_raw.get("summary", True),
            ),
            quality_gate=QualityGateRules(
                max_invalid_ratio=quality_gate_raw.get("max_invalid_ratio"),
                max_warning_count=quality_gate_raw.get("max_warning_count"),
                require_unique_ids=quality_gate_raw.get("require_unique_ids", True),
                fail_on_violation=quality_gate_raw.get("fail_on_violation", False),
            ),
            crs=CrsRules(
                source=crs_raw.get("source"),
                target=crs_raw.get("target"),
                always_xy=crs_raw.get("always_xy", True),
            ),
            schema_version=schema_version,
        )


def evaluate_filter(row: dict[str, Any], rule: FilterRule) -> bool:
    exists = rule.field in row and row.get(rule.field) not in (None, "")
    value = row.get(rule.field)
    if rule.op == "exists":
        return exists
    if rule.op == "missing":
        return not exists
    if rule.op == "eq":
        return value == rule.value
    if rule.op == "ne":
        return value != rule.value
    if rule.op == "in":
        return value in (rule.value or [])
    if rule.op == "not_in":
        return value not in (rule.value or [])
    left = _as_number(value)
    right = _as_number(rule.value)
    if left is None or right is None:
        return False
    if rule.op == "gt":
        return left > right
    if rule.op == "gte":
        return left >= right
    if rule.op == "lt":
        return left < right
    if rule.op == "lte":
        return left <= right
    return True


def _as_number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
