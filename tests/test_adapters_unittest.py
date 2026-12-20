# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock

from geodataskills import GeoDataIngestionSkill
from geodataskills.adapters.geotiff import convert_geotiff
from geodataskills.adapters.pointcloud import convert_pointcloud
from geodataskills.contracts import json_schema_errors
from geodataskills.output import dataset_to_dict
from geodataskills.planner import inspect_source, plan_rules


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
HAS_RASTERIO = importlib.util.find_spec("rasterio") is not None
HAS_LASPY = importlib.util.find_spec("laspy") is not None
HAS_LAZRS = importlib.util.find_spec("lazrs") is not None


class GeoPackageAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()
        self.path = EXAMPLES / "sample_points.gpkg"

    def test_deep_conversion(self) -> None:
        dataset = self.skill.ingest(self.path, dataset_id="gpkg")
        self.assertEqual(len(dataset.objects), 3)
        obj = dataset.objects[0]
        self.assertEqual(obj.source.source_type, "geopackage")
        self.assertEqual(obj.geometry.type, "point")
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:4326")
        self.assertEqual(obj.geometry.coordinates, [120.1201, 30.2501])
        self.assertAlmostEqual(obj.attributes["risk"], 82.0)
        self.assertEqual(obj.attributes["category"], "risk-area")
        self.assertEqual(obj.attributes["_layer"], "points")
        codes = [event.code for event in dataset.report.events]
        self.assertIn("geopackage_layer_converted", codes)
        self.assertNotIn("professional_format_metadata_only", codes)
        self.assertTrue(obj.quality.valid)
        self.assertEqual(json_schema_errors(dataset_to_dict(dataset), "unified-dataset-v1"), [])

    def test_inspect_and_plan_recognise_converted_adapter(self) -> None:
        report = inspect_source(self.path)
        self.assertFalse(report["metadata_only"])
        self.assertEqual(report["adapter"]["adapter_status"], "converted")
        self.assertEqual(report["adapter"]["crs"], ["EPSG:4326"])
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(report["geometry_types"], {"point": 3})
        plan = plan_rules(self.path)
        self.assertEqual(plan["needs_confirmation"], [])
        self.assertIn("deep adapter", plan["assumptions"][-1].lower())

    def test_all_object_ids_are_unique_across_layers(self) -> None:
        dataset = self.skill.ingest(self.path, dataset_id="gpkg")
        ids = [obj.id for obj in dataset.objects]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(item.startswith("points:") for item in ids))


@unittest.skipUnless(HAS_RASTERIO, "rasterio optional dependency is not installed")
class GeoTiffAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()
        self.path = EXAMPLES / "sample_grid.tif"

    def test_deep_conversion_metadata_stats_and_footprint(self) -> None:
        dataset = self.skill.ingest(self.path, dataset_id="tif")
        self.assertEqual(len(dataset.objects), 1)
        obj = dataset.objects[0]
        self.assertEqual(obj.source.source_type, "geotiff")
        self.assertEqual(obj.geometry.type, "polygon")
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:4326")
        self.assertAlmostEqual(obj.geometry.coordinates[0][0][0], 120.0)
        self.assertAlmostEqual(obj.geometry.coordinates[0][0][1], 30.22)
        self.assertEqual(obj.attributes["data_kind"], "raster")
        self.assertEqual(obj.attributes["width"], 8)
        self.assertEqual(obj.attributes["height"], 8)
        self.assertEqual(obj.attributes["band_count"], 1)
        self.assertEqual(obj.attributes["descriptions"], ["elevation"])
        self.assertEqual(obj.attributes["nodata"], -9999.0)
        stats = obj.attributes["band_stats"][0]
        self.assertAlmostEqual(stats["min"], 5.0)
        self.assertAlmostEqual(stats["max"], 36.5)
        self.assertEqual(stats["valid_samples"], 64)
        codes = [event.code for event in dataset.report.events]
        self.assertIn("geotiff_converted", codes)
        self.assertNotIn("professional_format_metadata_only", codes)
        self.assertEqual(json_schema_errors(dataset_to_dict(dataset), "unified-dataset-v1"), [])

    def test_plan_uses_crs_from_file(self) -> None:
        report = inspect_source(self.path)
        self.assertFalse(report["metadata_only"])
        self.assertEqual(report["adapter"]["crs"], ["EPSG:4326"])
        self.assertEqual(report["geometry_types"], {"polygon": 1})
        plan = plan_rules(self.path)
        self.assertEqual(plan["needs_confirmation"], [])

    def test_missing_dependency_falls_back_to_metadata_only(self) -> None:
        with mock.patch.dict(sys.modules, {"rasterio": None}):
            payload = convert_geotiff(self.path)
        self.assertEqual(payload["adapter_status"], "metadata-only")
        self.assertIn("rasterio", payload["note"])
        self.assertTrue(payload["dependency_status"]["dependencies"])


@unittest.skipUnless(HAS_LASPY, "laspy optional dependency is not installed")
class PointCloudAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()
        self.path = EXAMPLES / "sample_cloud.las"

    def test_las_deep_conversion(self) -> None:
        dataset = self.skill.ingest(self.path, dataset_id="las")
        self.assertEqual(len(dataset.objects), 1)
        obj = dataset.objects[0]
        self.assertEqual(obj.source.source_type, "point-cloud")
        self.assertEqual(obj.geometry.type, "point-cloud")
        self.assertEqual(obj.geometry.spatial_ref, "EPSG:4326")
        self.assertEqual(len(obj.geometry.coordinates), 5)
        self.assertEqual(obj.geometry.coordinates[0], [120.1, 30.2, 12.0])
        self.assertEqual(obj.attributes["point_count"], 5)
        self.assertEqual(obj.attributes["classification_counts"], {"2": 3, "5": 2})
        self.assertFalse(obj.attributes["sample"]["sampled"])
        self.assertEqual(obj.render.preferred_geometry, "point-cloud")
        codes = [event.code for event in dataset.report.events]
        self.assertIn("pointcloud_converted", codes)
        self.assertNotIn("professional_format_metadata_only", codes)
        self.assertEqual(json_schema_errors(dataset_to_dict(dataset), "unified-dataset-v1"), [])

    def test_sampling_cap_is_explicit(self) -> None:
        payload = convert_pointcloud(self.path, max_points=2)
        obj = payload["objects"][0]
        self.assertEqual(len(obj["geometry"]["coordinates"]), 2)
        self.assertTrue(obj["attributes"]["sample"]["sampled"])
        self.assertEqual(obj["attributes"]["sample"]["sampled_count"], 2)
        self.assertEqual(obj["attributes"]["sample"]["stride"], 3)

    @unittest.skipUnless(HAS_LAZRS, "lazrs optional dependency is not installed")
    def test_laz_deep_conversion(self) -> None:
        dataset = self.skill.ingest(EXAMPLES / "sample_cloud.laz", dataset_id="laz")
        obj = dataset.objects[0]
        self.assertEqual(obj.geometry.type, "point-cloud")
        self.assertEqual(obj.attributes["point_count"], 5)
        self.assertEqual(len(obj.geometry.coordinates), 5)

    def test_plan_does_not_require_xy_fields(self) -> None:
        report = inspect_source(self.path)
        self.assertFalse(report["metadata_only"])
        self.assertEqual(report["geometry_types"], {"point-cloud": 1})
        plan = plan_rules(self.path)
        self.assertEqual(plan["needs_confirmation"], [])

    def test_missing_dependency_falls_back_to_metadata_only(self) -> None:
        with mock.patch.dict(sys.modules, {"laspy": None}):
            payload = convert_pointcloud(self.path)
        self.assertEqual(payload["adapter_status"], "metadata-only")
        self.assertIn("laspy", payload["note"])


if __name__ == "__main__":
    unittest.main()
