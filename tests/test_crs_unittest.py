# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import importlib.util
from pathlib import Path
import unittest

from geodataskills import GeoDataIngestionSkill
from geodataskills.contracts import json_schema_errors
from geodataskills.output import dataset_to_dict
from geodataskills.rules import RuleProfile


ROOT = Path(__file__).resolve().parents[1]
HAS_PYPROJ = importlib.util.find_spec("pyproj") is not None
HAS_RASTERIO = importlib.util.find_spec("rasterio") is not None


@unittest.skipUnless(HAS_PYPROJ, "pyproj optional dependency is not installed")
class CrsTransformTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()
        self.source = ROOT / "examples" / "sample_points.csv"

    def test_ingest_transforms_to_target_crs(self) -> None:
        from pyproj import Transformer

        dataset = self.skill.ingest(
            self.source,
            coordinate_system="EPSG:4326",
            dataset_id="crs-test",
            rules={"crs": {"target": "EPSG:3857"}},
        )
        obj = dataset.objects[0]
        expected_x, expected_y = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform(120.1201, 30.2501)
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:3857")
        self.assertAlmostEqual(obj.geometry.coordinates[0], expected_x, places=4)
        self.assertAlmostEqual(obj.geometry.coordinates[1], expected_y, places=4)
        self.assertEqual(obj.geometry.coordinates[2], 12.0)
        self.assertAlmostEqual(obj.geometry.bbox[0], expected_x, places=4)
        self.assertGreater(dataset.bounds.min_x, 1_000_000)
        self.assertIn("crs_transformed", [event.code for event in dataset.report.events])
        self.assertEqual(json_schema_errors(dataset_to_dict(dataset), "unified-dataset-v1"), [])

    def test_rule_crs_source_used_when_coordinate_system_absent(self) -> None:
        dataset = self.skill.ingest(
            self.source,
            rules={"crs": {"source": "EPSG:4326", "target": "EPSG:3857"}},
        )
        self.assertEqual(dataset.objects[0].source.coordinate_system, "EPSG:4326")
        self.assertEqual(dataset.objects[0].geometry.spatial_ref, "EPSG:3857")

    def test_missing_source_crs_raises(self) -> None:
        with self.assertRaisesRegex(ValueError, "source CRS"):
            self.skill.ingest(self.source, rules={"crs": {"target": "EPSG:3857"}})

    def test_invalid_crs_raises(self) -> None:
        with self.assertRaisesRegex(ValueError, "Invalid CRS transformation"):
            self.skill.ingest(
                self.source,
                coordinate_system="EPSG:4326",
                rules={"crs": {"target": "EPSG:not-a-code"}},
            )

    def test_rule_schema_accepts_crs_section(self) -> None:
        raw = {
            "schema_version": "1.0",
            "crs": {"source": "EPSG:4326", "target": "EPSG:3857", "always_xy": True},
        }
        profile = RuleProfile.from_dict(raw)
        self.assertEqual(profile.crs.target, "EPSG:3857")
        self.assertEqual(json_schema_errors(profile.to_dict(), "rule-profile-v1"), [])
        self.assertEqual(RuleProfile.from_dict(profile.to_dict()).crs.target, "EPSG:3857")

    @unittest.skipUnless(HAS_RASTERIO, "rasterio optional dependency is not installed")
    def test_geotiff_footprint_can_be_transformed(self) -> None:
        dataset = self.skill.ingest(
            ROOT / "examples" / "sample_grid.tif",
            rules={"crs": {"target": "EPSG:3857"}},
        )
        obj = dataset.objects[0]
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:3857")
        self.assertGreater(obj.geometry.coordinates[0][0][0], 1_000_000)
        self.assertGreater(obj.geometry.bbox[0], 1_000_000)
        self.assertTrue(obj.quality.valid)


if __name__ == "__main__":
    unittest.main()
