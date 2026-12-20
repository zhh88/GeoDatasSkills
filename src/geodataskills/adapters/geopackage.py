# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""GeoPackage deep adapter built on Python's standard library (sqlite3 + WKB).

Reads feature tables listed by ``gpkg_geometry_columns`` / ``gpkg_contents``,
decodes GeoPackage binary geometries (WKB) and maps the SRS identifier from
``gpkg_spatial_ref_sys`` (e.g. ``EPSG:4326``). No optional dependency needed.
"""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path
from typing import Any

GEOMETRY_NAMES = {
    1: "point",
    2: "line",
    3: "polygon",
    4: "multi-point",
    5: "multi-line",
    6: "multi-polygon",
}
RENDER_PREFERENCE = {
    "point": "point",
    "line": "path",
    "polygon": "polygon",
    "multi-point": "point",
    "multi-line": "path",
    "multi-polygon": "polygon",
    "unknown": "unknown",
}


class _WkbReader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.order = "<"

    def _unpack(self, fmt: str) -> Any:
        size = struct.calcsize(fmt)
        if self.pos + size > len(self.data):
            raise ValueError("Truncated WKB geometry")
        value = struct.unpack_from(self.order + fmt, self.data, self.pos)[0]
        self.pos += size
        return value

    def _bytes(self, count: int) -> bytes:
        if self.pos + count > len(self.data):
            raise ValueError("Truncated WKB geometry")
        chunk = self.data[self.pos:self.pos + count]
        self.pos += count
        return chunk

    def _point(self, dims: int) -> list[float]:
        return [float(self._unpack("d")) for _ in range(dims)]

    def _linestring(self, dims: int) -> list[list[float]]:
        count = self._unpack("I")
        return [self._point(dims) for _ in range(count)]

    def read_geometry(self) -> tuple[str, Any]:
        order = self._bytes(1)[0]
        if order not in (0, 1):
            raise ValueError(f"Invalid WKB byte order {order}")
        self.order = "<" if order == 1 else ">"
        wkb_type = self._unpack("I")
        if wkb_type >= 3000:
            base, dims = wkb_type - 3000, 3
        elif wkb_type >= 2000:
            base, dims = wkb_type - 2000, 2
        elif wkb_type >= 1000:
            base, dims = wkb_type - 1000, 3
        else:
            base, dims = wkb_type, 2

        if base == 1:
            return "point", self._point(dims)
        if base == 2:
            return "line", self._linestring(dims)
        if base == 3:
            ring_count = self._unpack("I")
            return "polygon", [self._linestring(dims) for _ in range(ring_count)]
        if base == 4:
            count = self._unpack("I")
            points = []
            for _ in range(count):
                child_type, child_coords = self.read_geometry()
                if child_type != "point":
                    raise ValueError("MultiPoint child is not a point")
                points.append(child_coords)
            return "multi-point", points
        if base == 5:
            count = self._unpack("I")
            lines = []
            for _ in range(count):
                child_type, child_coords = self.read_geometry()
                if child_type != "line":
                    raise ValueError("MultiLineString child is not a line")
                lines.append(child_coords)
            return "multi-line", lines
        if base == 6:
            count = self._unpack("I")
            polygons = []
            for _ in range(count):
                child_type, child_coords = self.read_geometry()
                if child_type != "polygon":
                    raise ValueError("MultiPolygon child is not a polygon")
                polygons.append(child_coords)
            return "multi-polygon", polygons
        if base == 7:
            return "unknown", []
        raise ValueError(f"Unsupported WKB geometry type {wkb_type}")


def _decode_geometry(blob: bytes) -> tuple[str, Any, int]:
    """Decode a GeoPackage geometry blob into (type, coordinates, srs_id)."""

    if len(blob) < 8 or blob[:2] != b"GP":
        raise ValueError("Not a GeoPackage geometry blob (missing 'GP' magic)")
    flags = blob[3]
    envelope = (flags >> 1) & 0x07
    envelope_size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(envelope)
    if envelope_size is None:
        raise ValueError(f"Invalid GeoPackage envelope code {envelope}")
    srs_id = int.from_bytes(blob[4:8], "little", signed=True)
    offset = 8 + envelope_size
    if offset > len(blob):
        raise ValueError("Truncated GeoPackage geometry header")
    geometry_type, coordinates = _WkbReader(blob[offset:]).read_geometry()
    return geometry_type, coordinates, srs_id


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _srs_label(connection: sqlite3.Connection, srs_id: int | None) -> str | None:
    if srs_id is None:
        return None
    try:
        row = connection.execute(
            "SELECT organization, organization_coordsys_id FROM gpkg_spatial_ref_sys WHERE srs_id = ?",
            (srs_id,),
        ).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    organization, code = row[0], row[1]
    if not organization or str(organization).upper() in {"NONE", "UNDEFINED"}:
        return None
    return f"{organization}:{code}"


def convert_geopackage(path: Path) -> dict[str, Any]:
    """Convert every feature table in a GeoPackage to adapter objects."""

    if not path.is_file():
        raise FileNotFoundError(f"GeoPackage not found: {path}")
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    try:
        tables = connection.execute(
            "SELECT table_name, data_type, identifier, description, srs_id, min_x, min_y, max_x, max_y "
            "FROM gpkg_contents WHERE data_type = 'features' ORDER BY table_name"
        ).fetchall()
        geometry_columns = {
            row["table_name"]: row
            for row in connection.execute(
                "SELECT table_name, column_name, geometry_type_name, srs_id FROM gpkg_geometry_columns"
            ).fetchall()
        }

        layers: list[dict[str, Any]] = []
        raw_objects: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        for table in tables:
            table_name = table["table_name"]
            geom_meta = geometry_columns.get(table_name)
            if geom_meta is None:
                continue
            geometry_column = geom_meta["column_name"]
            srs_label = _srs_label(connection, geom_meta["srs_id"])
            rows = connection.execute(f"SELECT * FROM {_quote_identifier(table_name)}").fetchall()
            layer_count = 0
            flagged: set[str] = set()
            for row in rows:
                blob = row[geometry_column]
                geometry_type, coordinates = "unknown", []
                if blob is not None:
                    try:
                        geometry_type, coordinates, _blob_srs = _decode_geometry(bytes(blob))
                    except ValueError as exc:
                        events.append(
                            {
                                "level": "warning",
                                "code": "geopackage_geometry_invalid",
                                "message": f"{table_name}: {exc}",
                            }
                        )
                        flagged.add("invalid")
                attributes = {
                    key: _json_attribute(row[key]) for key in row.keys() if key != geometry_column
                }
                fallback_id = f"{table_name}-{len(raw_objects) + 1}"
                raw_id = None
                for key in ("id", "fid", "objectid", "ogc_fid"):
                    for existing in attributes:
                        if existing.lower() == key and attributes[existing] not in (None, ""):
                            raw_id = attributes[existing]
                            break
                    if raw_id is not None:
                        break
                object_id = f"{table_name}:{raw_id if raw_id is not None else fallback_id}"
                modified = dict(attributes)
                modified.setdefault("_layer", table_name)
                raw_objects.append(
                    {
                        "id": object_id,
                        "geometry": {
                            "type": geometry_type,
                            "coordinates": coordinates,
                            "spatial_ref": srs_label,
                        },
                        "attributes": modified,
                        "render": {"preferred_geometry": RENDER_PREFERENCE.get(geometry_type, "unknown")},
                    }
                )
                layer_count += 1
            layers.append(
                {
                    "name": table_name,
                    "identifier": table["identifier"],
                    "feature_count": layer_count,
                    "geometry_type": geom_meta["geometry_type_name"],
                    "srs": srs_label,
                }
            )
            events.append(
                {
                    "level": "info",
                    "code": "geopackage_layer_converted",
                    "message": f"Converted GeoPackage layer '{table_name}' ({layer_count} features, {srs_label or 'unknown SRS'}).",
                }
            )
        if not layers:
            events.append(
                {
                    "level": "warning",
                    "code": "geopackage_no_feature_layers",
                    "message": "No feature tables were found in the GeoPackage.",
                }
            )
        return {
            "adapter": "geopackage",
            "adapter_status": "converted",
            "source_type": "geopackage",
            "objects": raw_objects,
            "events": events,
            "input_count": len(raw_objects),
            "layers": layers,
        }
    finally:
        connection.close()


def _json_attribute(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return f"<binary {len(raw)} bytes>"
    if isinstance(value, memoryview):
        return bytes(value).decode("utf-8", errors="replace")
    return value
