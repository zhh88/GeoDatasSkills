# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from .models import SourceType

# TIFF tags defined by the GeoTIFF specification (model pixel scale, tiepoints,
# transformation matrix and GeoKey directory). Their presence marks a TIFF as
# georeferenced; ordinary photos saved as .tif/.tiff must stay images.
_GEOTIFF_TAGS = {33550, 33922, 34264, 34735, 34736, 34737}


def _tiff_has_geotiff_tags(path: Path) -> bool:
    try:
        file_size = path.stat().st_size
        with path.open("rb") as handle:
            header = handle.read(16)
            if len(header) < 8:
                return False
            if header[:2] == b"II":
                order = "<"
            elif header[:2] == b"MM":
                order = ">"
            else:
                return False
            magic = struct.unpack(order + "H", header[2:4])[0]
            if magic == 42:
                ifd_offset = struct.unpack(order + "I", header[4:8])[0]
                count_size, entry_size, offset_size = 2, 12, 4
            elif magic == 43:
                if len(header) < 16:
                    return False
                ifd_offset = struct.unpack(order + "Q", header[8:16])[0]
                count_size, entry_size, offset_size = 8, 20, 8
            else:
                return False

            seen: set[int] = set()
            for _ in range(4):
                if ifd_offset <= 0 or ifd_offset in seen or ifd_offset + count_size > file_size:
                    break
                seen.add(ifd_offset)
                handle.seek(ifd_offset)
                raw_count = handle.read(count_size)
                if len(raw_count) < count_size:
                    break
                count = struct.unpack(order + ("H" if count_size == 2 else "Q"), raw_count)[0]
                if count > 4096:
                    break
                entries = handle.read(count * entry_size)
                if len(entries) < count * entry_size:
                    break
                for index in range(count):
                    start = index * entry_size
                    tag = struct.unpack(order + "H", entries[start:start + 2])[0]
                    if tag in _GEOTIFF_TAGS:
                        return True
                next_raw = handle.read(offset_size)
                if len(next_raw) < offset_size:
                    break
                ifd_offset = struct.unpack(order + ("I" if offset_size == 4 else "Q"), next_raw)[0]
    except (OSError, struct.error):
        return False
    return False


def _detect_tiff_type(path: Path) -> SourceType:
    # A non-existent path has no content to inspect: keep the historical
    # extension-based answer so callers can classify names before downloading.
    if not path.is_file():
        return "geotiff"
    return "geotiff" if _tiff_has_geotiff_tags(path) else "image"


def detect_source_type(source: str | Path | Any) -> SourceType:
    if isinstance(source, (str, Path)):
        path = Path(source)
        suffix = path.suffix.lower()
        if suffix == ".csv":
            return "csv"
        if suffix == ".tsv":
            return "tsv"
        if suffix in {".geojson"}:
            return "geojson"
        if suffix == ".json":
            return "json"
        if suffix == ".wkt":
            return "wkt"
        if suffix == ".gpx":
            return "gpx"
        if suffix == ".shp":
            return "shapefile"
        if suffix == ".gpkg":
            return "geopackage"
        if suffix in {".kml", ".kmz"}:
            return "kml"
        if suffix in {".tif", ".tiff"}:
            return _detect_tiff_type(path)
        if suffix == ".geotiff":
            return "geotiff"
        if suffix in {".las", ".laz", ".ply", ".pcd"}:
            return "point-cloud"
        if suffix in {".glb", ".gltf"}:
            return "gltf"
        if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
            return "image"
        if suffix in {".mp4", ".mov", ".avi", ".mkv"}:
            return "video"
        if suffix in {".txt", ".md"}:
            return "text"
        return "unknown"

    if isinstance(source, dict):
        source_type = source.get("type")
        if source_type in {"Feature", "FeatureCollection"}:
            return "geojson"
        if source_type == "CityJSON" or "CityObjects" in source:
            return "cityjson"
        if "asset" in source and "geometricError" in source and "root" in source:
            return "3d-tiles"
        if "points" in source and isinstance(source["points"], list):
            return "trajectory"
        if "series" in source and isinstance(source["series"], list):
            return "sensor-series"
        if "geometry" in source:
            return "geojson"
        return "json"

    if isinstance(source, list):
        return "json"

    return "unknown"
