# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from .adapters.geopackage import convert_geopackage
from .adapters.geotiff import convert_geotiff
from .adapters.kml import convert_kml
from .adapters.pointcloud import convert_pointcloud
from .adapters.shapefile import convert_shapefile

OPTIONAL_DEPENDENCIES = {
    "shapefile": ["shapefile"],  # pyshp import name
    "geopackage": [],  # stdlib sqlite3 + built-in WKB decoder
    "geotiff": ["rasterio"],
    "point-cloud": ["laspy", "lazrs"],
    "kml": [],  # stdlib xml.etree + zipfile
    "cityjson": [],
    "3d-tiles": [],
    "gltf": [],
}


def dependency_status(source_type: str) -> dict[str, Any]:
    deps = OPTIONAL_DEPENDENCIES.get(source_type, [])
    return {
        "source_type": source_type,
        "dependencies": [
            {"name": dep, "available": importlib.util.find_spec(dep) is not None}
            for dep in deps
        ],
    }


def load_professional_source(path: Path, source_type: str) -> Any:
    if source_type == "geopackage":
        return convert_geopackage(path)
    if source_type == "geotiff":
        return convert_geotiff(path)
    if source_type == "point-cloud":
        return convert_pointcloud(path)
    if source_type == "shapefile":
        return convert_shapefile(path)
    if source_type == "kml":
        return convert_kml(path)
    if source_type in {"cityjson", "3d-tiles", "gltf"}:
        return _load_metadata_or_json(path, source_type)

    status = dependency_status(source_type)
    return {
        "source_type": source_type,
        "uri": str(path),
        "name": path.name,
        "adapter_status": "metadata-only",
        "dependency_status": status,
        "suggestions": _install_suggestions(source_type),
        "note": f"{source_type} detected; deep conversion is not implemented yet, registered as metadata-only.",
    }


def _load_metadata_or_json(path: Path, source_type: str) -> dict[str, Any]:
    import json

    if path.suffix.lower() in {".json", ".gltf"}:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return {"source_type": source_type, "metadata": data}
    return {
        "source_type": source_type,
        "uri": str(path),
        "name": path.name,
        "adapter_status": "metadata-only",
        "note": "Binary model registered as metadata-only asset.",
    }


def _install_suggestions(source_type: str) -> list[str]:
    if source_type == "shapefile":
        return ["pip install pyshp"]
    if source_type == "geotiff":
        return ["pip install rasterio"]
    if source_type == "point-cloud":
        return ["pip install laspy lazrs"]
    return []
