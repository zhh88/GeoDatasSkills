# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from geodataskills.jobs import apply_job
from geodataskills.rules import RuleProfile
from geodataskills.skill import GeoDataIngestionSkill

ROOT = Path(__file__).resolve().parents[1]


def _feature_collection(geometry: dict) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "id": "F1", "properties": {"name": "test"}, "geometry": geometry}],
    }


class GeometryQualityTests(unittest.TestCase):
    def test_self_intersecting_polygon_is_invalid(self) -> None:
        dataset = GeoDataIngestionSkill().ingest(
            _feature_collection(
                {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
            ),
            rules={"schema_version": "1.0"},
        )
        quality = dataset.objects[0].quality
        self.assertFalse(quality.valid)
        self.assertTrue(any("self-intersects" in warning for warning in quality.warnings), quality.warnings)

    def test_unclosed_polygon_is_invalid_when_closing_is_disabled(self) -> None:
        dataset = GeoDataIngestionSkill().ingest(
            _feature_collection(
                {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]]}
            ),
            rules={"schema_version": "1.0", "geometry": {"close_polygons": False}},
        )
        quality = dataset.objects[0].quality
        self.assertFalse(quality.valid)
        self.assertTrue(any("not closed" in warning for warning in quality.warnings), quality.warnings)

    def test_non_finite_coordinate_is_invalid(self) -> None:
        dataset = GeoDataIngestionSkill().ingest(
            _feature_collection({"type": "Point", "coordinates": [float("nan"), 30.0]}),
            rules={"schema_version": "1.0"},
        )
        quality = dataset.objects[0].quality
        self.assertFalse(quality.valid)
        self.assertTrue(any("non-finite" in warning for warning in quality.warnings), quality.warnings)

    def test_short_line_is_invalid(self) -> None:
        dataset = GeoDataIngestionSkill().ingest(
            _feature_collection({"type": "LineString", "coordinates": [[120.0, 30.0]]}),
            rules={"schema_version": "1.0"},
        )
        quality = dataset.objects[0].quality
        self.assertFalse(quality.valid)
        self.assertTrue(any("at least 2 positions" in warning for warning in quality.warnings), quality.warnings)


class QualityGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dups = self.root / "dups.csv"
        self.dups.write_text("id,lng,lat\nA,120,30\nA,121,31\nB,122,32\n", encoding="utf-8")

    def test_duplicate_ids_and_thresholds_fail_and_are_reported(self) -> None:
        profile = RuleProfile.from_dict(
            {
                "schema_version": "1.0",
                "quality_gate": {"max_invalid_ratio": 0, "require_unique_ids": True, "fail_on_violation": True},
            }
        )
        dataset = GeoDataIngestionSkill().ingest(self.dups, coordinate_system="EPSG:4326", rules=profile)
        gate = dataset.report.quality_gate
        self.assertFalse(gate["passed"])
        self.assertTrue(gate["enforced"])
        self.assertIn("unique_ids", gate["failed_checks"])
        self.assertEqual(gate["metrics"]["duplicate_id_count"], 1)
        self.assertEqual(gate["checks"][0]["duplicate_ids"], ["A"])
        # always attached to exported report and schema-valid
        exported = dataset.to_dict()
        self.assertTrue(exported["report"]["quality_gate"]["enforced"])

    def test_gate_passes_when_duplicates_not_required_and_thresholds_met(self) -> None:
        profile = RuleProfile.from_dict(
            {
                "schema_version": "1.0",
                "quality_gate": {"require_unique_ids": False, "max_invalid_ratio": 0.0, "fail_on_violation": True},
            }
        )
        dataset = GeoDataIngestionSkill().ingest(self.dups, coordinate_system="EPSG:4326", rules=profile)
        self.assertTrue(dataset.report.quality_gate["passed"])

    def test_invalid_ratio_threshold(self) -> None:
        profile = RuleProfile.from_dict(
            {"schema_version": "1.0", "quality_gate": {"max_invalid_ratio": 0.5, "require_unique_ids": True}}
        )
        dataset = GeoDataIngestionSkill().ingest(
            ROOT / "examples" / "sample_gaps.csv", coordinate_system="EPSG:4326", rules=profile
        )
        gate = dataset.report.quality_gate
        self.assertFalse(gate["passed"])
        self.assertIn("invalid_ratio", gate["failed_checks"])
        self.assertEqual(gate["metrics"]["invalid_count"], 2)

    def test_apply_job_reports_gate_failed_but_keeps_artifacts_for_diagnosis(self) -> None:
        rules = {
            "schema_version": "1.0",
            "quality_gate": {"max_invalid_ratio": 0, "fail_on_violation": True},
        }
        summary = apply_job(
            self.dups, self.root / "job", rules=rules, coordinate_system="EPSG:4326", dataset_id="gate-test", html=False
        )
        self.assertEqual(summary["status"], "gate_failed")
        self.assertFalse(summary["quality_gate"]["passed"])
        for name in ("dataset.json", "manifest.json", "rules.json", "job.json"):
            self.assertTrue((self.root / "job" / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
