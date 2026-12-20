# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Version constants and helpers for the GeoDatasSkills contracts."""

from __future__ import annotations

__version__ = "0.11.0"

MODEL_SCHEMA_VERSION = "1.2"
RULE_SCHEMA_VERSION = "1.0"
MANIFEST_SCHEMA_VERSION = "1.0"


def check_schema_version(value: object, expected: str, label: str) -> str:
    """Return a valid version string or raise ValueError for incompatible input.

    Only the major version has to match. Minor versions are backward compatible.
    """

    if value is None:
        return expected
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} schema_version must be a non-empty string")
    expected_major = expected.split(".", 1)[0]
    actual_major = value.split(".", 1)[0]
    if actual_major != expected_major:
        raise ValueError(
            f"Unsupported {label} schema_version {value!r}; expected major version {expected_major}.x"
        )
    return value
