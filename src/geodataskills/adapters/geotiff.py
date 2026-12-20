# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""GeoTIFF deep adapter backed by rasterio (optional dependency).

Extracts raster metadata (size, bands, dtype, CRS, transform, tags), a bounded
band-statistics sample and the georeferenced footprint polygon. Pixel payloads
are intentionally not embedded in the unified model.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from . import metadata_only_payload


def _finite(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def convert_geotiff(path: Path, *, stats_max_dim: int = 64) -> dict[str, Any]:
    try:
        import rasterio
    except ImportError:
        return metadata_only_payload(
            "geotiff",
            path,
            missing=["rasterio"],
            note="geotiff detected; install optional dependency 'rasterio' for deep raster metadata extraction.",
            suggestions=["pip install rasterio"],
        )

    with rasterio.open(path) as src:
        crs_label = src.crs.to_string() if src.crs else None
        bounds = src.bounds
        ring = [
            [
                [float(bounds.left), float(bounds.bottom)],
                [float(bounds.right), float(bounds.bottom)],
                [float(bounds.right), float(bounds.top)],
                [float(bounds.left), float(bounds.top)],
                [float(bounds.left), float(bounds.bottom)],
            ]
        ]
        transform = src.transform
        try:
            affine = [float(value) for value in tuple(transform)[:6]]
        except Exception:  # noqa: BLE001 - exotic transforms should not fail ingestion
            affine = None

        attributes: dict[str, Any] = {
            "data_kind": "raster",
            "driver": src.driver,
            "width": int(src.width),
            "height": int(src.height),
            "band_count": int(src.count),
            "dtypes": [str(item) for item in src.dtypes],
            "nodata": _finite(src.nodata),
            "crs": crs_label,
            "resolution": [float(value) for value in src.res],
            "bounds": [float(bounds.left), float(bounds.bottom), float(bounds.right), float(bounds.top)],
            "transform": affine,
            "block_shapes": [list(shape) for shape in (src.block_shapes or [])],
            "overviews": [list(src.overviews(index)) for index in range(1, min(src.count, 16) + 1)],
            "color_interp": [str(getattr(item, "name", item)) for item in (src.colorinterp or [])],
            "descriptions": [item for item in (src.descriptions or [])],
            "tags": {str(key): str(value) for key, value in (src.tags() or {}).items()},
            "band_tags": [
                {str(key): str(value) for key, value in (src.tags(index) or {}).items()}
                for index in range(1, min(src.count, 16) + 1)
            ],
        }

        band_stats: list[dict[str, Any]] = []
        if src.width > 0 and src.height > 0:
            sample_shape = (min(src.height, stats_max_dim), min(src.width, stats_max_dim))
            for band_index in range(1, min(src.count, 32) + 1):
                try:
                    sample = src.read(band_index, out_shape=sample_shape, masked=True)
                    compressed = sample.compressed()
                    if compressed.size:
                        band_stats.append(
                            {
                                "band": band_index,
                                "min": _finite(float(compressed.min())),
                                "max": _finite(float(compressed.max())),
                                "mean": _finite(float(compressed.mean())),
                                "valid_samples": int(compressed.size),
                                "sampled": True,
                            }
                        )
                    else:
                        band_stats.append({"band": band_index, "min": None, "max": None, "mean": None, "valid_samples": 0, "sampled": True})
                except Exception as exc:  # noqa: BLE001 - stats are best effort
                    band_stats.append({"band": band_index, "error": f"{type(exc).__name__}: {exc}"})
        attributes["band_stats"] = band_stats

        height = src.height
        width = src.width
        message = f"Converted GeoTIFF {path.name}: {width}x{height}, {src.count} band(s), CRS {crs_label or 'unknown'}."

    return {
        "adapter": "geotiff",
        "adapter_status": "converted",
        "source_type": "geotiff",
        "objects": [
            {
                "id": path.stem,
                "geometry": {"type": "polygon", "coordinates": ring, "spatial_ref": crs_label},
                "attributes": attributes,
                "render": {"preferred_geometry": "polygon"},
            }
        ],
        "events": [{"level": "info", "code": "geotiff_converted", "message": message}],
        "input_count": 1,
    }
