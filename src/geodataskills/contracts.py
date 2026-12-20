# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Versioned JSON Schema contracts shipped with the package.

The schema files are the public interchange contract. This module loads and
exports them, and offers dependency-free structural validation for the two
objects produced most often (dataset exports and ingest manifests). When the
optional ``jsonschema`` package is installed the validation is upgraded to full
JSON Schema Draft 2020-12 checking.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .versioning import MANIFEST_SCHEMA_VERSION, MODEL_SCHEMA_VERSION, check_schema_version

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"

SCHEMA_FILES: dict[str, str] = {
    "unified-dataset-v1": "unified-dataset-v1.schema.json",
    "rule-profile-v1": "rule-profile-v1.schema.json",
    "ingest-manifest-v1": "ingest-manifest-v1.schema.json",
}


def available_schemas() -> list[str]:
    return sorted(SCHEMA_FILES)


def load_schema(name: str) -> dict[str, Any]:
    if name not in SCHEMA_FILES:
        raise KeyError(f"Unknown schema {name!r}; available: {', '.join(available_schemas())}")
    return json.loads((SCHEMA_DIR / SCHEMA_FILES[name]).read_text(encoding="utf-8"))


def export_schemas(directory: str | Path) -> list[Path]:
    """Copy all shipped schema files into *directory* and return their paths."""

    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, filename in SCHEMA_FILES.items():
        path = target / filename
        path.write_text(
            json.dumps(load_schema(name), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        written.append(path)
    return written


def json_schema_errors(instance: Any, schema_name: str) -> list[str] | None:
    """Return JSON Schema errors, or None when jsonschema is not installed."""

    try:
        import jsonschema  # type: ignore[import-not-found]
    except ImportError:
        return None
    validator = jsonschema.Draft202012Validator(load_schema(schema_name))
    errors: list[str] = []
    for error in sorted(validator.iter_errors(instance), key=lambda item: list(item.absolute_path)):
        location = "/".join(str(part) for part in error.absolute_path) or "$"
        errors.append(f"{location}: {error.message}")
    return errors


def _matches_type(value: Any, type_name: str) -> bool:
    if type_name == "null":
        return value is None
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_name == "string":
        return isinstance(value, str)
    if type_name == "array":
        return isinstance(value, list)
    if type_name == "object":
        return isinstance(value, dict)
    return True


def validate_instance_against_schema(instance: Any, schema: dict[str, Any], *, path: str = "$") -> list[dict[str, str]]:
    """Validate the JSON Schema subset used by the shipped rule contract.

    This is intentionally dependency-free so strict RuleProfile validation also
    works when the optional ``jsonschema`` package is not installed. Supported
    keywords: type (string or list), enum, pattern, minimum, maximum,
    properties, required, additionalProperties, items, minItems, maxItems.
    """

    errors: list[dict[str, str]] = []
    if not isinstance(schema, dict):
        return errors
    declared_type = schema.get("type")
    if declared_type is not None:
        allowed = [declared_type] if isinstance(declared_type, str) else list(declared_type)
        if not any(_matches_type(instance, item) for item in allowed):
            errors.append({"path": path, "message": f"expected type {' or '.join(allowed)}"})
            return errors
    if "enum" in schema and instance not in schema["enum"]:
        errors.append({"path": path, "message": f"must be one of {schema['enum']!r}"})
    if isinstance(instance, str) and "pattern" in schema:
        try:
            if re.search(schema["pattern"], instance) is None:
                errors.append({"path": path, "message": f"must match pattern {schema['pattern']!r}"})
        except re.error:
            pass
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append({"path": path, "message": f"must be >= {schema['minimum']}"})
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append({"path": path, "message": f"must be <= {schema['maximum']}"})
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append({"path": f"{path}.{key}", "message": "is required"})
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            child = f"{path}.{key}"
            if key in properties:
                errors.extend(validate_instance_against_schema(value, properties[key], path=child))
            elif additional is False:
                errors.append({"path": child, "message": "additional property is not allowed"})
            elif isinstance(additional, dict):
                errors.extend(validate_instance_against_schema(value, additional, path=child))
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append({"path": path, "message": f"must contain at least {schema['minItems']} items"})
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append({"path": path, "message": f"must contain at most {schema['maxItems']} items"})
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate_instance_against_schema(item, item_schema, path=f"{path}[{index}]"))
    return errors


def validate_rule_profile_dict(data: Any) -> list[dict[str, str]]:
    """Return structured schema errors for a RuleProfile payload (possibly empty)."""

    if not isinstance(data, dict):
        return [{"path": "$", "message": "RuleProfile must be a JSON object"}]
    return validate_instance_against_schema(data, load_schema("rule-profile-v1"))


def validate_dataset_dict(data: Any) -> dict[str, Any]:
    """Structurally validate an exported dataset dict and compute summary issues."""

    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return {"valid": False, "errors": ["dataset must be a JSON object"], "warnings": [], "object_count": 0, "invalid_count": 0}

    dataset_id = data.get("dataset_id")
    if not isinstance(dataset_id, str) or not dataset_id:
        errors.append("dataset_id must be a non-empty string")
    try:
        schema_version = check_schema_version(data.get("schema_version"), MODEL_SCHEMA_VERSION, "UnifiedDataSet")
    except ValueError as exc:
        schema_version = None
        errors.append(str(exc))
    if "schema_version" not in data:
        errors.append("schema_version is required")

    objects = data.get("objects")
    if not isinstance(objects, list):
        errors.append("objects must be an array")
        objects = []

    invalid_count = 0
    for index, obj in enumerate(objects):
        if not isinstance(obj, dict):
            errors.append(f"objects[{index}] must be an object")
            continue
        if not isinstance(obj.get("id"), str) or not obj.get("id"):
            errors.append(f"objects[{index}].id must be a non-empty string")
        source = obj.get("source")
        if source is not None and not isinstance(source, dict):
            errors.append(f"objects[{index}].source must be an object when present")
        geometry = obj.get("geometry")
        if not isinstance(geometry, dict) or not isinstance(geometry.get("type"), str):
            errors.append(f"objects[{index}].geometry.type is required")
        quality = obj.get("quality")
        if isinstance(quality, dict) and quality.get("valid") is False:
            invalid_count += 1

    statistics = data.get("statistics")
    if statistics is not None:
        if not isinstance(statistics, dict):
            errors.append("statistics must be an object or null")
        elif statistics.get("object_count") != len(objects):
            errors.append(
                f"statistics.object_count ({statistics.get('object_count')}) does not match objects length ({len(objects)})"
            )

    summary = data.get("summary")
    if isinstance(summary, dict):
        object_count = summary.get("object_count")
        if object_count is not None and object_count != len(objects):
            warnings.append(
                f"summary.object_count ({object_count}) does not match objects length ({len(objects)})"
            )

    schema_errors = json_schema_errors(data, "unified-dataset-v1")
    if schema_errors:
        errors.extend(f"schema: {item}" for item in schema_errors)

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "object_count": len(objects),
        "invalid_count": invalid_count,
        "schema_version": schema_version,
        "json_schema_checked": schema_errors is not None,
    }


def validate_manifest_dict(data: Any) -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return {"valid": False, "errors": ["manifest must be a JSON object"]}
    try:
        check_schema_version(data.get("manifest_version"), MANIFEST_SCHEMA_VERSION, "Manifest")
    except ValueError as exc:
        errors.append(str(exc))
    if "manifest_version" not in data:
        errors.append("manifest_version is required")
    for key in ("engine", "generated_at", "dataset_id", "schema_version", "input", "rules", "output"):
        if key not in data:
            errors.append(f"{key} is required")
    schema_errors = json_schema_errors(data, "ingest-manifest-v1")
    if schema_errors:
        errors.extend(f"schema: {item}" for item in schema_errors)
    return {"valid": not errors, "errors": errors, "json_schema_checked": schema_errors is not None}
