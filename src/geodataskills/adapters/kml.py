# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""KML / KMZ deep adapter built on the standard library (xml.etree + zipfile).

Reads Placemark elements with Point / LineString / Polygon / MultiGeometry,
plus ExtendedData, name, description and TimeStamp/TimeSpan text. KML
coordinates are WGS84 lon,lat[,alt], so objects get ``EPSG:4326``.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

GEOMETRY_TAGS = {"Point", "LineString", "LinearRing", "Polygon", "MultiGeometry"}
RENDER_MAP = {
    "point": "point",
    "line": "path",
    "polygon": "polygon",
    "multi-point": "point",
    "multi-line": "path",
    "multi-polygon": "polygon",
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element if _local(child.tag) == name]


def _first_descendant(element: ET.Element, name: str) -> ET.Element | None:
    for node in element.iter():
        if _local(node.tag) == name:
            return node
    return None


def _parse_coordinates(text: str | None) -> list[list[float]]:
    if not text:
        return []
    coordinates: list[list[float]] = []
    for token in text.split():
        parts = token.split(",")
        if len(parts) < 2:
            continue
        try:
            coordinates.append([float(part) for part in parts])
        except ValueError:
            continue
    return coordinates


def _parse_geometry(element: ET.Element) -> tuple[str, Any]:
    tag = _local(element.tag)
    if tag == "Point":
        coordinates = _parse_coordinates(_first_descendant(element, "coordinates").text if _first_descendant(element, "coordinates") is not None else None)
        return "point", coordinates[0] if coordinates else []
    if tag in {"LineString", "LinearRing"}:
        node = _first_descendant(element, "coordinates")
        return "line", _parse_coordinates(node.text if node is not None else None)
    if tag == "Polygon":
        rings: list[list[list[float]]] = []
        for boundary_tag in ("outerBoundaryIs", "innerBoundaryIs"):
            for boundary in _children(element, boundary_tag):
                node = _first_descendant(boundary, "coordinates")
                ring = _parse_coordinates(node.text if node is not None else None)
                if ring:
                    if ring[0] != ring[-1]:
                        ring = ring + [ring[0]]
                    rings.append(ring)
        return "polygon", rings
    if tag == "MultiGeometry":
        geometries = [_parse_geometry(child) for child in element if _local(child.tag) in GEOMETRY_TAGS]
        if not geometries:
            return "unknown", []
        kinds = {kind for kind, _ in geometries}
        if kinds == {"point"}:
            return "multi-point", [coords for _, coords in geometries]
        if kinds == {"line"}:
            return "multi-line", [coords for _, coords in geometries]
        if kinds == {"polygon"}:
            return "multi-polygon", [coords for _, coords in geometries]
        return "unknown", []
    return "unknown", []


def _extended_data(placemark: ET.Element) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for node in placemark.iter():
        tag = _local(node.tag)
        if tag == "Data" and node.get("name"):
            value_node = _first_descendant(node, "value")
            result[node.get("name", "")] = value_node.text.strip() if value_node is not None and value_node.text else ""
        elif tag == "SimpleData" and node.get("name"):
            result[node.get("name", "")] = (node.text or "").strip()
    return result


def _parse_kml_bytes(data: bytes, origin: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid KML document in {origin}: {exc}") from exc
    objects: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    stem = Path(origin).stem if origin else "kml"
    for placemark in root.iter():
        if _local(placemark.tag) != "Placemark":
            continue
        attributes: dict[str, Any] = {}
        name_node = _children(placemark, "name")
        if name_node and (name_node[0].text or "").strip():
            attributes["name"] = name_node[0].text.strip()
        description_node = _children(placemark, "description")
        if description_node and description_node[0].text:
            attributes["description"] = description_node[0].text.strip()
        style_node = _children(placemark, "styleUrl")
        if style_node and style_node[0].text:
            attributes["style_url"] = style_node[0].text.strip()
        attributes.update(_extended_data(placemark))
        when = _first_descendant(placemark, "when")
        if when is not None and when.text:
            attributes["when"] = when.text.strip()
        begin = _first_descendant(placemark, "begin")
        end = _first_descendant(placemark, "end")
        if begin is not None and begin.text:
            attributes["begin"] = begin.text.strip()
        if end is not None and end.text:
            attributes["end"] = end.text.strip()

        geometry_type, coordinates = "unknown", []
        for child in placemark:
            if _local(child.tag) in GEOMETRY_TAGS:
                geometry_type, coordinates = _parse_geometry(child)
                break
        base_id = placemark.get("id") or attributes.get("name") or f"{stem}-{len(objects) + 1}"
        object_id = str(base_id)
        used = {item["id"] for item in objects}
        while object_id in used:
            object_id = f"{object_id}-{len(objects) + 1}"
        objects.append(
            {
                "id": object_id,
                "geometry": {"type": geometry_type, "coordinates": coordinates, "spatial_ref": "EPSG:4326"},
                "attributes": attributes,
                "render": {"preferred_geometry": RENDER_MAP.get(geometry_type, "unknown")},
            }
        )
    return objects, events


def convert_kml(path: Path) -> dict[str, Any]:
    objects: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    suffix = path.suffix.lower()
    if suffix == ".kmz":
        try:
            with zipfile.ZipFile(path) as archive:
                names = [name for name in archive.namelist() if name.lower().endswith(".kml")]
                if not names:
                    raise ValueError("KMZ archive contains no .kml document")
                preferred = "doc.kml" if "doc.kml" in names else names[0]
                ordered = [preferred] + [name for name in names if name != preferred]
                for name in ordered:
                    parsed, _ = _parse_kml_bytes(archive.read(name), name)
                    objects.extend(parsed)
        except zipfile.BadZipFile as exc:
            raise ValueError(f"Invalid KMZ archive: {path}") from exc
    else:
        parsed, _ = _parse_kml_bytes(path.read_bytes(), path.name)
        objects.extend(parsed)

    # Ensure unique ids across multiple KML documents in a KMZ.
    seen: set[str] = set()
    for index, item in enumerate(objects):
        base = item["id"]
        candidate = base
        suffix_index = 2
        while candidate in seen:
            candidate = f"{base}-{suffix_index}"
            suffix_index += 1
        item["id"] = candidate
        seen.add(candidate)

    events.append(
        {
            "level": "info",
            "code": "kml_converted",
            "message": f"Converted KML/KMZ {path.name}: {len(objects)} placemarks, CRS EPSG:4326 (WGS84).",
        }
    )
    return {
        "adapter": "kml",
        "adapter_status": "converted",
        "source_type": "kml",
        "objects": objects,
        "events": events,
        "input_count": len(objects),
    }
