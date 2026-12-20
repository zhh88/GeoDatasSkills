# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Shapefile deep adapter backed by pyshp (the ``shapefile`` module, optional)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import metadata_only_payload

GEOMETRY_MAP = {
    "Point": "point",
    "LineString": "line",
    "LinearRing": "line",
    "Polygon": "polygon",
    "MultiPoint": "multi-point",
    "MultiLineString": "multi-line",
    "MultiPolygon": "multi-polygon",
}
RENDER_MAP = {
    "point": "point",
    "line": "path",
    "polygon": "polygon",
    "multi-point": "point",
    "multi-line": "path",
    "multi-polygon": "polygon",
    "unknown": "unknown",
}


def _encoding_of(path: Path) -> str | None:
    cpg = path.with_suffix(".cpg")
    if cpg.is_file():
        try:
            value = cpg.read_text(encoding="ascii", errors="ignore").strip()
        except OSError:
            return None
        if value:
            return value
    return None


def _crs_label(path: Path) -> str | None:
    prj = path.with_suffix(".prj")
    if not prj.is_file():
        return None
    try:
        wkt = prj.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    try:
        from pyproj import CRS

        return CRS.from_wkt(wkt).to_string()
    except Exception:  # noqa: BLE001 - fall back to a regex-only label
        pass
    match = re.search(r'(?:AUTHORITY|ID)\s*\[\s*"EPSG"\s*,\s*"?(\d+)"?\s*\]', wkt, flags=re.IGNORECASE)
    if match:
        return f"EPSG:{match.group(1)}"
    return None


def _open_reader(module: Any, path: Path) -> Any:
    encoding = _encoding_of(path)
    if encoding:
        return module.Reader(str(path), encoding=encoding, encodingErrors="replace")
    try:
        return module.Reader(str(path))
    except UnicodeDecodeError:
        return module.Reader(str(path), encoding="gbk", encodingErrors="replace")


def convert_shapefile(path: Path) -> dict[str, Any]:
    try:
        import shapefile  # type: ignore[import-not-found]  # pyshp
    except ImportError:
        return metadata_only_payload(
            "shapefile",
            path,
            missing=["shapefile"],
            note="shapefile detected; install optional dependency 'pyshp' (import name 'shapefile') for deep conversion.",
            suggestions=["pip install pyshp"],
        )

    reader = _open_reader(shapefile, path)
    try:
        field_names = [field[0] for field in reader.fields[1:]]
        records = list(reader.records())
        shapes = list(reader.shapes())
        crs_label = _crs_label(path)
        stem = path.stem
        used_ids: set[str] = set()
        objects: list[dict[str, Any]] = []
        geometry_types: dict[str, int] = {}
        for index, (shape, record) in enumerate(zip(shapes, records)):
            attributes = {name: _json_value(record[i]) for i, name in enumerate(field_names) if i < len(record)}
            raw_geometry = getattr(shape, "__geo_interface__", None)
            if isinstance(raw_geometry, dict) and isinstance(raw_geometry.get("geometry"), dict):
                raw_geometry = raw_geometry["geometry"]
            geometry_type = "unknown"
            coordinates: Any = []
            if isinstance(raw_geometry, dict):
                geometry_type = GEOMETRY_MAP.get(str(raw_geometry.get("type")), "unknown")
                coordinates = _to_lists(raw_geometry.get("coordinates", []))
            geometry_types[geometry_type] = geometry_types.get(geometry_type, 0) + 1
            raw_id = None
            for key in ("id", "fid", "objectid", "ogc_fid"):
                for attribute in attributes:
                    if attribute.lower() == key and attributes[attribute] not in (None, ""):
                        raw_id = attributes[attribute]
                        break
                if raw_id is not None:
                    break
            object_id = str(raw_id) if raw_id is not None else f"{stem}-{index}"
            while object_id in used_ids:
                object_id = f"{object_id}-{index}"
            used_ids.add(object_id)
            objects.append(
                {
                    "id": object_id,
                    "geometry": {"type": geometry_type, "coordinates": coordinates, "spatial_ref": crs_label},
                    "attributes": attributes,
                    "render": {"preferred_geometry": RENDER_MAP.get(geometry_type, "unknown")},
                }
            )
    finally:
        reader.close()

    return {
        "adapter": "shapefile",
        "adapter_status": "converted",
        "source_type": "shapefile",
        "objects": objects,
        "events": [
            {
                "level": "info",
                "code": "shapefile_converted",
                "message": f"Converted Shapefile {path.name}: {len(objects)} features, CRS {crs_label or 'unknown'}.",
            }
        ],
        "input_count": len(objects),
        "fields": field_names,
        "geometry_types": geometry_types,
    }


def _json_value(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", errors="replace")
    return value


def _to_lists(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        return [_to_lists(item) for item in value]
    return value
