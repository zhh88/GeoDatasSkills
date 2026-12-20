# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Real CRS transformation for normalized geometries (optional pyproj dependency)."""

from __future__ import annotations

from typing import Any

from .coordinates import compute_bbox_from_coordinates
from .models import TransformEvent


def _require_pyproj() -> tuple[Any, Any]:
    try:
        from pyproj import CRS, Transformer
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise RuntimeError(
            "CRS transformation requires pyproj. Install the optional extra: pip install 'geodataskills[crs]'"
        ) from exc
    return CRS, Transformer


def transform_coordinates(coordinates: Any, transformer: Any) -> Any:
    """Recursively transform coordinate arrays (point / line / polygon / multi / point-cloud).

    Only the first two ordinates are transformed; any further ordinates (z/m) are kept as-is.
    """

    if isinstance(coordinates, (list, tuple)):
        if len(coordinates) >= 2 and all(
            isinstance(value, (int, float)) and not isinstance(value, bool) for value in coordinates[:2]
        ):
            x, y = float(coordinates[0]), float(coordinates[1])
            new_x, new_y = transformer.transform(x, y)
            return [float(new_x), float(new_y), *[float(value) for value in coordinates[2:]]]
        return [transform_coordinates(item, transformer) for item in coordinates]
    return coordinates


def build_transformer(source_crs: str | None, target_crs: str | None, *, always_xy: bool = True) -> Any | None:
    """Build a pyproj transformer once; return None when no target is set."""

    if not target_crs:
        return None
    if not source_crs:
        raise ValueError(
            "CRS transformation requires a source CRS: pass coordinate_system=... or set rules.crs.source"
        )
    CRS, Transformer = _require_pyproj()
    try:
        source = CRS.from_user_input(source_crs)
        target = CRS.from_user_input(target_crs)
        return Transformer.from_crs(source, target, always_xy=always_xy)
    except Exception as exc:  # pyproj.exceptions.CRSError / ProjError
        raise ValueError(f"Invalid CRS transformation {source_crs!r} -> {target_crs!r}: {exc}") from exc


def transform_object(obj: Any, transformer: Any, target_crs: str) -> bool:
    """Transform one object geometry in place; return True if coordinates changed."""

    coordinates = obj.geometry.coordinates
    if coordinates is None or coordinates == [] or coordinates == ():
        return False
    try:
        new_coordinates = transform_coordinates(coordinates, transformer)
    except Exception as exc:
        raise ValueError(f"Failed to transform geometry of object {obj.id!r}: {exc}") from exc
    obj.geometry.coordinates = new_coordinates
    obj.geometry.bbox = compute_bbox_from_coordinates(new_coordinates)
    obj.geometry.spatial_ref = target_crs
    return True


def transform_objects(
    objects: list[Any],
    source_crs: str | None,
    target_crs: str | None,
    *,
    always_xy: bool = True,
) -> list[TransformEvent]:
    """Transform every object geometry in place and return report events."""

    if not target_crs:
        return []
    transformer = build_transformer(source_crs, target_crs, always_xy=always_xy)
    transformed = 0
    for obj in objects:
        if transform_object(obj, transformer, target_crs):
            transformed += 1
    return [
        TransformEvent(
            level="info",
            code="crs_transformed",
            message=f"Transformed {transformed} geometry(ies) from {source_crs} to {target_crs} (always_xy={always_xy}).",
        )
    ]
