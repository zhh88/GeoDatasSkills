#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Run a deterministic end-to-end GeoDatasSkills showcase on synthetic samples.

Usage (from the repository root):

    python examples/demo_walkthrough.py

Artifacts are written to ``outputs/walkthrough/`` (gitignored):
inspect → plan → apply → validate → CRS projection → deep adapters → batch.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from geodataskills import GeoDataIngestionSkill, __version__  # noqa: E402
from geodataskills.batch import load_batch_spec, run_batch  # noqa: E402
from geodataskills.contracts import validate_dataset_dict  # noqa: E402
from geodataskills.jobs import apply_job  # noqa: E402
from geodataskills.manifest import verify_manifest  # noqa: E402
from geodataskills.planner import inspect_source, plan_rules  # noqa: E402


def main() -> int:
    output = (ROOT / "outputs" / "walkthrough").resolve()
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    examples = ROOT / "examples"
    source = examples / "sample_points.csv"
    print(f"GeoDatasSkills {__version__} walkthrough -> {output}")

    # 1. inspect
    inspection = inspect_source(source, coordinate_system="EPSG:4326")
    print(
        f"[1] inspect: {inspection['record_count']} records, x={inspection['inferred_mapping']['x']}, "
        f"y={inspection['inferred_mapping']['y']}, warnings={len(inspection['warnings'])}"
    )

    # 2. plan
    plan = plan_rules(source, coordinate_system="EPSG:4326")
    rules_path = output / "rules.json"
    rules_path.write_text(json.dumps(plan["draft_rules"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[2] plan: draft fields={sorted(plan['draft_rules']['fields'])}, needs_confirmation={plan['needs_confirmation']}")

    # 3. apply (deterministic engine)
    job = output / "points-job"
    summary = apply_job(
        source,
        job,
        rules=plan["draft_rules"],
        coordinate_system="EPSG:4326",
        dataset_id="walkthrough-points",
    )
    print(f"[3] apply: {summary['objects']} objects, artifacts={sorted(summary['artifacts'])}")

    # 4. validate + manifest verification
    dataset_dict = json.loads((job / "dataset.json").read_text(encoding="utf-8"))
    manifest = json.loads((job / "manifest.json").read_text(encoding="utf-8"))
    validation = validate_dataset_dict(dataset_dict)
    check = verify_manifest(manifest, dataset_dict)
    print(
        f"[4] validate: valid={validation['valid']}, manifest_match={check['valid']}, "
        f"content_sha256={manifest['output']['content_sha256'][:16]}..."
    )

    # 5. real CRS transform (pyproj optional)
    skill = GeoDataIngestionSkill()
    if importlib.util.find_spec("pyproj") is not None:
        transformed = skill.ingest(
            source,
            coordinate_system="EPSG:4326",
            dataset_id="walkthrough-crs",
            rules={"crs": {"target": "EPSG:3857"}},
        )
        first = transformed.objects[0].geometry
        print(
            f"[5] CRS projection: EPSG:4326 -> {first.spatial_ref}, "
            f"first point={[round(value, 2) for value in first.coordinates[:2]]}"
        )
    else:
        print("[5] CRS projection: skipped (optional dependency pyproj is not installed)")

    # 6. deep adapters (optional dependencies are skipped gracefully)
    samples = [
        ("GeoPackage", "sample_points.gpkg", None),
        ("GeoTIFF", "sample_grid.tif", "rasterio"),
        ("LAS/LAZ point cloud", "sample_cloud.laz", "laspy"),
        ("Shapefile", "sample_points.shp", "shapefile"),
        ("KML", "sample_places.kml", None),
    ]
    print("[6] deep adapters:")
    for label, filename, dependency in samples:
        if dependency and importlib.util.find_spec(dependency) is None:
            print(f"    - {label}: skipped (install optional dependency '{dependency}')")
            continue
        try:
            dataset = skill.ingest(examples / filename, dataset_id=f"walkthrough-{filename}")
            geometry = dataset.statistics.geometry_types
            event_codes = [event.code for event in dataset.report.events]
            metadata_only = any(code == "professional_format_metadata_only" for code in event_codes)
            print(
                f"    - {label}: objects={len(dataset.objects)}, geometry={geometry}, "
                f"metadata_only={metadata_only}"
            )
        except Exception as exc:  # noqa: BLE001 - demo should keep going
            print(f"    - {label}: skipped ({type(exc).__name__}: {exc})")

    # 7. multi-source batch (conservative: only sources without confirmations are applied)
    spec, batch_base = load_batch_spec(examples / "sample_batch.json")
    batch_report = run_batch(spec, output / "batch", base_dir=batch_base, apply=True)
    print(f"[7] batch --apply: {batch_report['summary']}")

    print()
    print("Open these artifacts:")
    print(f"  report:   {job / 'report.html'}")
    print(f"  dataset:  {job / 'dataset.json'}")
    print(f"  manifest: {job / 'manifest.json'}")
    print(f"  batch:    {batch_report['report_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
