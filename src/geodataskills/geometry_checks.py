# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Dependency-free geometry integrity checks used by the quality gate.

These are deliberately conservative: they find *definite* structural problems
(non-finite coordinates, short lines, unclosed/degenerate rings, self
intersecting polygon rings) without reinterpreting the user's geometry.
Complex topological repairs are left to the domain tools, not silently
invented here.
"""

from __future__ import annotations

import math
from typing import Any

SUPPORTED_TYPES = {
    "point",
    "line",
    "polygon",
    "multi-point",
    "multi-line",
    "multi-polygon",
    "trajectory",
    "point-cloud",
}
_TOPOLOGY_POINT_LIMIT = 256


def _is_position(value: Any) -> bool:
    return (
        isinstance(value, (list, tuple))
        and len(value) >= 2
        and not isinstance(value[0], (list, tuple, dict))
    )


def _iter_positions(value: Any):
    if _is_position(value):
        yield value
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_positions(item)


def _as_xy(point: Any) -> tuple[float, float] | None:
    try:
        x = float(point[0])
        y = float(point[1])
    except (TypeError, ValueError, IndexError):
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return x, y


def _orientation(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> bool:
    return (
        min(a[0], b[0]) - 1e-12 <= p[0] <= max(a[0], b[0]) + 1e-12
        and min(a[1], b[1]) - 1e-12 <= p[1] <= max(a[1], b[1]) + 1e-12
    )


def _segments_intersect(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)
    eps = 1e-12
    if ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and (
        (o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps)
    ):
        return True
    if abs(o1) <= eps and _on_segment(a, b, c):
        return True
    if abs(o2) <= eps and _on_segment(a, b, d):
        return True
    if abs(o3) <= eps and _on_segment(c, d, a):
        return True
    if abs(o4) <= eps and _on_segment(c, d, b):
        return True
    return False


def _ring_self_intersects(points: list[Any]) -> bool:
    """Check a closed ring of up to 256 vertices for non-adjacent crossings."""

    if len(points) < 4 or len(points) > _TOPOLOGY_POINT_LIMIT:
        return False
    xy = [_as_xy(point) for point in points]
    if any(point is None for point in xy):
        return False
    ring = xy[:-1] if xy[0] == xy[-1] else xy
    count = len(ring)
    if count < 3:
        return False
    for i in range(count):
        a, b = ring[i], ring[(i + 1) % count]
        for j in range(i + 1, count):
            if j == i or j == (i + 1) % count or (j + 1) % count == i:
                continue
            c, d = ring[j], ring[(j + 1) % count]
            if _segments_intersect(a, b, c, d):
                return True
    return False


def _numeric_errors(positions: list[Any]) -> list[str]:
    for point in positions:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            return ["coordinates contain a malformed position"]
        for index, value in enumerate(point[:3]):
            if index == 2 and value is None:
                continue
            if isinstance(value, bool):
                return ["coordinates contain a boolean instead of a number"]
            try:
                number = float(value)
            except (TypeError, ValueError):
                return ["coordinates contain a non-numeric value"]
            if not math.isfinite(number):
                return ["coordinates contain a non-finite value"]
    return []


def _check_line(points: list[Any], label: str) -> list[str]:
    errors: list[str] = []
    if len(points) < 2:
        errors.append(f"{label} requires at least 2 positions")
    return errors


def _check_ring(ring: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(ring, (list, tuple)):
        return ["polygon ring must be an array of positions"]
    points = list(_iter_positions(ring)) if ring and _is_position(ring[0]) else []
    if len(points) < 4:
        errors.append("polygon ring has fewer than 4 positions")
        return errors
    if tuple(points[0][:2]) != tuple(points[-1][:2]):
        errors.append("polygon ring is not closed")
    if _ring_self_intersects(points):
        errors.append("polygon ring self-intersects")
    return errors


def _check_polygon(coordinates: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(coordinates, (list, tuple)) or not coordinates:
        return ["polygon has no rings"]
    for ring in coordinates:
        errors.extend(_check_ring(ring))
    return errors


def validate_geometry(geometry_type: str | None, coordinates: Any) -> tuple[list[str], list[str]]:
    """Return ``(errors, warnings)`` for a normalized geometry.

    Errors are hard data-quality failures (they change ``quality.valid`` to
    false). Warnings are currently reserved for future advisory checks.
    """

    gtype = geometry_type or "unknown"
    if gtype not in SUPPORTED_TYPES:
        return [], []
    positions = list(_iter_positions(coordinates))
    if not positions:
        return [f"{gtype} has no coordinates"], []
    numeric = _numeric_errors(positions)
    if numeric:
        return numeric, []

    errors: list[str] = []
    if gtype == "point":
        if not _is_position(coordinates):
            errors.append("point coordinates must be a single position")
    elif gtype in {"line", "trajectory"}:
        errors.extend(_check_line(positions, gtype))
    elif gtype == "polygon":
        errors.extend(_check_polygon(coordinates))
    elif gtype == "multi-point":
        if not positions:
            errors.append("multi-point has no positions")
    elif gtype == "multi-line":
        if not isinstance(coordinates, (list, tuple)) or not coordinates:
            errors.append("multi-line has no lines")
        else:
            for line in coordinates:
                errors.extend(_check_line(list(_iter_positions(line)), "multi-line part"))
    elif gtype == "multi-polygon":
        if not isinstance(coordinates, (list, tuple)) or not coordinates:
            errors.append("multi-polygon has no polygons")
        else:
            for polygon in coordinates:
                errors.extend(_check_polygon(polygon))
    return errors, []
