# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Deep adapters for professional geospatial formats.

Every adapter returns an ``adapter payload`` dict consumed by
``normalize.normalize_professional_payload``:

* ``adapter_status == "converted"``: ``objects`` contains dicts with
  ``id``, ``geometry`` ({type, coordinates, spatial_ref?}), ``attributes``,
  optional ``render`` and optional ``modality``.
* ``adapter_status == "metadata-only"``: the source was detected but cannot be
  deeply converted (e.g. an optional dependency is missing).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def metadata_only_payload(
    source_type: str,
    path: Path,
    *,
    missing: list[str],
    note: str,
    suggestions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "source_type": source_type,
        "uri": str(path),
        "name": path.name,
        "adapter_status": "metadata-only",
        "adapter_error": note,
        "dependency_status": {
            "source_type": source_type,
            "dependencies": [{"name": name, "available": False} for name in missing],
        },
        "suggestions": suggestions or [],
        "note": note,
    }
