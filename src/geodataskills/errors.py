# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Structured error types used by the deterministic engine.

The CLI and the DSH tools surface ``code`` and ``details`` so an agent can react
to a specific failure (for example ask the user for a CRS) instead of only
printing a Python traceback.
"""

from __future__ import annotations

from typing import Any


class GeoDataSkillsError(ValueError):
    """Base class for user-correctable GeoDatasSkills errors."""

    code = "E_GEODATA"

    def __init__(self, message: str, *, code: str | None = None, details: Any = None) -> None:
        super().__init__(message)
        if code:
            self.code = code
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": str(self), "details": self.details}


class RuleValidationError(GeoDataSkillsError):
    """A RuleProfile payload did not satisfy the shipped JSON Schema."""

    code = "E_RULE_INVALID"

    def __init__(self, message: str, errors: list[dict[str, str]] | None = None) -> None:
        super().__init__(message, code="E_RULE_INVALID", details=errors or [])
        self.errors = errors or []

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": str(self), "errors": self.errors}


class SourceLimitError(GeoDataSkillsError):
    """An input exceeded a configured resource limit."""

    code = "E_SOURCE_LIMIT"
