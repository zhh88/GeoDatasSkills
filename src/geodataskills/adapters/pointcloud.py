# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""LAS/LAZ point-cloud deep adapter backed by laspy (optional dependency).

One unified object represents a point cloud: header statistics and a bounded
sample of points (up to ``max_points``) as ``point-cloud`` geometry. Full point
payloads stay in the original file; the sample is marked explicitly.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from . import metadata_only_payload


def _read_crs(header: Any) -> str | None:
    try:
        parsed = header.parse_crs()
    except Exception:  # noqa: BLE001 - CRS parsing is best effort across LAS versions
        return None
    if parsed is None:
        return None
    try:
        return parsed.to_string()
    except Exception:  # noqa: BLE001
        return None


def convert_pointcloud(path: Path, *, max_points: int = 5000) -> dict[str, Any]:
    try:
        import laspy
    except ImportError:
        return metadata_only_payload(
            "point-cloud",
            path,
            missing=["laspy"],
            note="point-cloud detected; install optional dependency 'laspy' (and 'lazrs' for LAZ) for deep conversion.",
            suggestions=["pip install laspy lazrs"],
        )
    try:
        import numpy as np
    except ImportError:  # pragma: no cover - laspy depends on numpy
        return metadata_only_payload(
            "point-cloud",
            path,
            missing=["numpy"],
            note="point-cloud detected; numpy is required alongside laspy for deep conversion.",
            suggestions=["pip install numpy"],
        )

    las = laspy.read(path)
    header = las.header
    point_count = int(header.point_count)
    dimensions = [str(name) for name in las.point_format.dimension_names]
    try:
        dimension_names = [str(name).lower() for name in dimensions]
    except Exception:  # noqa: BLE001
        dimension_names = dimensions

    x = np.asarray(las.x, dtype=float)
    y = np.asarray(las.y, dtype=float)
    z = np.asarray(las.z, dtype=float)
    if point_count > 0 and x.size:
        xmin, xmax = float(x.min()), float(x.max())
        ymin, ymax = float(y.min()), float(y.max())
        zmin, zmax = float(z.min()), float(z.max())
        center = [float((xmin + xmax) / 2), float((ymin + ymax) / 2), float((zmin + zmax) / 2)]
    else:
        xmin = xmax = ymin = ymax = zmin = zmax = 0.0
        center = [0.0, 0.0, 0.0]

    dims_lower = {name.lower() for name in dimensions}
    attributes: dict[str, Any] = {
        "data_kind": "point-cloud",
        "point_format": int(header.point_format.id),
        "point_format_name": str(getattr(header.point_format, "name", header.point_format.id)),
        "version": str(header.version),
        "point_count": point_count,
        "dimensions": dimensions,
        "scales": [float(value) for value in header.scales],
        "offsets": [float(value) for value in header.offsets],
        "bounds": [xmin, ymin, zmin, xmax, ymax, zmax],
        "center": center,
        "has_color": {"red", "green", "blue"} <= dims_lower,
        "has_gps_time": "gps_time" in dims_lower,
        "has_intensity": "intensity" in dims_lower,
        "has_classification": "classification" in dims_lower,
    }
    if "intensity" in dims_lower and point_count > 0:
        intensity = np.asarray(las.intensity)
        attributes["intensity_range"] = [int(intensity.min()), int(intensity.max())]
    if "classification" in dims_lower and point_count > 0:
        classification = np.asarray(las.classification)
        counts = Counter(int(value) for value in classification)
        attributes["classification_counts"] = {str(key): int(value) for key, value in sorted(counts.items())}
    crs_label = _read_crs(header)

    if point_count > 0 and x.size:
        stride = max(1, int(np.ceil(point_count / max(1, int(max_points)))))
        indices = np.arange(0, point_count, stride)[: max(1, int(max_points))]
        coordinates = [
            [float(x[index]), float(y[index]), float(z[index])] for index in indices
        ]
        attributes["sample"] = {
            "sampled": int(len(coordinates)) < point_count,
            "sampled_count": int(len(coordinates)),
            "stride": stride,
        }
    else:
        coordinates = []

    return {
        "adapter": "point-cloud",
        "adapter_status": "converted",
        "source_type": "point-cloud",
        "objects": [
            {
                "id": path.stem,
                "geometry": {
                    "type": "point-cloud",
                    "coordinates": coordinates,
                    "bbox": [xmin, ymin, xmax, ymax],
                    "spatial_ref": crs_label,
                },
                "attributes": attributes,
                "render": {"preferred_geometry": "point-cloud", "lod_priority": 8},
            }
        ],
        "events": [
            {
                "level": "info",
                "code": "pointcloud_converted",
                "message": f"Converted point cloud {path.name}: {point_count} points, {len(coordinates)} included in geometry sample, CRS {crs_label or 'unknown'}.",
            }
        ],
        "input_count": 1,
    }
