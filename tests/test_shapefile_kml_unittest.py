# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock

from geodataskills import GeoDataIngestionSkill
from geodataskills.adapters.shapefile import convert_shapefile
from geodataskills.contracts import json_schema_errors
from geodataskills.output import dataset_to_dict
from geodataskills.planner import inspect_source, plan_rules


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
HAS_PYSHP = importlib.util.find_spec("shapefile") is not None


@unittest.skipUnless(HAS_PYSHP, "pyshp (shapefile) optional dependency is not installed")
class ShapefileAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()

    def test_points_shapefile_deep_conversion(self) -> None:
        dataset = self.skill.ingest(EXAMPLES / "sample_points.shp", dataset_id="shp")
        self.assertEqual(len(dataset.objects), 3)
        obj = dataset.objects[0]
        self.assertEqual(obj.source.source_type, "shapefile")
        self.assertEqual(obj.geometry.type, "point")
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:4326")
        self.assertEqual(obj.geometry.coordinates, [120.1201, 30.2501])
        self.assertEqual(obj.attributes["name"], "alpha")
        self.assertAlmostEqual(obj.attributes["risk"], 82.0)
        self.assertEqual(obj.attributes["category"], "risk-area")
        codes = [event.code for event in dataset.report.events]
        self.assertIn("shapefile_converted", codes)
        self.assertNotIn("professional_format_metadata_only", codes)
        self.assertTrue(obj.quality.valid)
        self.assertEqual(json_schema_errors(dataset_to_dict(dataset), "unified-dataset-v1"), [])

    def test_polygon_shapefile_deep_conversion(self) -> None:
        dataset = self.skill.ingest(EXAMPLES / "sample_polygons.shp", dataset_id="shp-poly")
        obj = dataset.objects[0]
        self.assertEqual(obj.geometry.type, "polygon")
        self.assertEqual(obj.geometry.coordinates[0][0], [120.1, 30.2])
        self.assertEqual(len(obj.geometry.coordinates[0]), 5)
        self.assertEqual(obj.attributes["name"], "risk district")
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:4326")

    def test_inspect_and_plan_use_prj_crs(self) -> None:
        report = inspect_source(EXAMPLES / "sample_points.shp")
        self.assertFalse(report["metadata_only"])
        self.assertEqual(report["adapter"]["adapter_status"], "converted")
        self.assertEqual(report["adapter"]["crs"], ["EPSG:4326"])
        self.assertEqual(report["geometry_types"], {"point": 3})
        plan = plan_rules(EXAMPLES / "sample_points.shp")
        self.assertEqual(plan["needs_confirmation"], [])

    def test_missing_dependency_falls_back_to_metadata_only(self) -> None:
        with mock.patch.dict(sys.modules, {"shapefile": None}):
            payload = convert_shapefile(EXAMPLES / "sample_points.shp")
        self.assertEqual(payload["adapter_status"], "metadata-only")
        self.assertIn("pyshp", payload["note"])
        self.assertTrue(payload["dependency_status"]["dependencies"])


class KmlAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()

    def _assert_kml(self, filename: str) -> None:
        dataset = self.skill.ingest(EXAMPLES / filename, dataset_id="kml")
        self.assertEqual(len(dataset.objects), 4)
        self.assertEqual(dataset.statistics.geometry_types, {"point": 1, "polygon": 1, "line": 1, "multi-point": 1})
        self.assertEqual([obj.id for obj in dataset.objects], ["kml-1", "kml-2", "kml-3", "kml-4"])
        first = dataset.objects[0]
        self.assertEqual(first.geometry.type, "point")
        self.assertEqual(first.geometry.coordinates, [120.1201, 30.2501, 12.0])
        self.assertEqual(first.attributes["name"], "Risk zone A")
        self.assertEqual(first.attributes["risk"], "82")
        self.assertEqual(first.attributes["category"], "risk-area")
        self.assertEqual(first.attributes["when"], "2026-06-20T10:00:00Z")
        self.assertTrue(all(obj.geometry.spatial_ref == "EPSG:4326" for obj in dataset.objects))
        polygon = dataset.objects[1]
        self.assertEqual(polygon.geometry.type, "polygon")
        self.assertEqual(polygon.geometry.coordinates[0][0], polygon.geometry.coordinates[0][-1])
        self.assertEqual(dataset.objects[2].geometry.type, "line")
        self.assertEqual(len(dataset.objects[2].geometry.coordinates), 3)
        self.assertEqual(dataset.objects[3].geometry.type, "multi-point")
        self.assertEqual(len(dataset.objects[3].geometry.coordinates), 2)
        codes = [event.code for event in dataset.report.events]
        self.assertIn("kml_converted", codes)
        self.assertNotIn("professional_format_metadata_only", codes)
        self.assertEqual(json_schema_errors(dataset_to_dict(dataset), "unified-dataset-v1"), [])

    def test_kml_deep_conversion(self) -> None:
        self._assert_kml("sample_places.kml")

    def test_kmz_deep_conversion(self) -> None:
        self._assert_kml("sample_places.kmz")

    def test_plan_kml_has_known_crs(self) -> None:
        report = inspect_source(EXAMPLES / "sample_places.kml")
        self.assertFalse(report["metadata_only"])
        self.assertEqual(report["adapter"]["crs"], ["EPSG:4326"])
        self.assertEqual(report["geometry_types"]["polygon"], 1)
        plan = plan_rules(EXAMPLES / "sample_places.kml")
        self.assertEqual(plan["needs_confirmation"], [])


if __name__ == "__main__":
    unittest.main()
