# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import json
from pathlib import Path
import unittest

from geodataskills.planner import inspect_source, plan_rules


ROOT = Path(__file__).resolve().parents[1]
POINTS = ROOT / "examples" / "sample_points.csv"


class PlannerTests(unittest.TestCase):
    def test_inspect_is_bounded_and_evidence_backed(self) -> None:
        report = inspect_source(POINTS, sample_size=2, coordinate_system="EPSG:4326")
        self.assertEqual(report["source_type"], "csv")
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(len(report["sample_rows"]), 2)
        self.assertEqual(report["inferred_mapping"]["x"], "lng")
        self.assertEqual(report["inferred_mapping"]["y"], "lat")
        self.assertEqual(report["inferred_mapping"]["value"], "risk")
        evidence = next(item for item in report["mapping_evidence"] if item["role"] == "x")
        self.assertEqual(evidence["field"], "lng")
        self.assertEqual(evidence["confidence"], 0.95)
        self.assertIn("exact alias", evidence["evidence"])
        self.assertTrue(report["schema"]["fields"])
        self.assertIn("candidate_fields", report)
        self.assertEqual(report["warnings"], [])

    def test_inspect_flags_unknown_crs_and_metadata_only(self) -> None:
        report = inspect_source(POINTS)
        self.assertTrue(any("coordinate_system" in item for item in report["warnings"]))
        city = inspect_source(ROOT / "examples" / "sample_city.json")
        self.assertTrue(city["metadata_only"])
        self.assertTrue(any("metadata-only" in item for item in city["warnings"]))

    def test_plan_proposes_fields_and_confirmation_items(self) -> None:
        plan = plan_rules(POINTS, coordinate_system="EPSG:4326")
        draft = plan["draft_rules"]
        self.assertEqual(draft["schema_version"], "1.0")
        self.assertEqual(draft["fields"]["x"], "lng")
        self.assertEqual(draft["fields"]["y"], "lat")
        self.assertEqual(draft["fields"]["time"], "time")
        self.assertEqual(draft["validation"]["required"], ["x", "y"])
        self.assertEqual(plan["needs_confirmation"], [])
        x_plan = next(item for item in plan["field_plan"] if item["role"] == "x")
        self.assertEqual(x_plan["source"], "inferred")
        self.assertEqual(x_plan["confidence"], 0.95)

    def test_plan_without_crs_requires_confirmation(self) -> None:
        plan = plan_rules(POINTS)
        self.assertIn("crs", [item["topic"] for item in plan["needs_confirmation"]])
        plan_with_crs = plan_rules(POINTS, coordinate_system="EPSG:4326")
        self.assertNotIn("crs", [item["topic"] for item in plan_with_crs["needs_confirmation"]])

    def test_low_confidence_coordinate_inference_is_flagged(self) -> None:
        rows = [
            {"id": "A", "a": "120.1", "b": "30.2"},
            {"id": "B", "a": "120.2", "b": "30.3"},
            {"id": "C", "a": "120.3", "b": "30.4"},
        ]
        plan = plan_rules(rows, coordinate_system="EPSG:4326")
        topics = {item["topic"] for item in plan["needs_confirmation"]}
        self.assertIn("field:x", topics)
        self.assertIn("field:y", topics)
        self.assertIn("heuristic", json.dumps(plan["field_plan"], ensure_ascii=False))
        self.assertEqual(plan["draft_rules"]["fields"]["x"], "a")
        self.assertEqual(plan["draft_rules"]["fields"]["y"], "b")

    def test_explicit_rules_override_inference(self) -> None:
        plan = plan_rules(POINTS, rules={"fields": {"x": "lng", "y": "lat", "value": "height"}}, coordinate_system="EPSG:4326")
        self.assertEqual(plan["draft_rules"]["fields"]["value"], "height")
        value_plan = next(item for item in plan["field_plan"] if item["role"] == "value")
        self.assertEqual(value_plan["source"], "rule")
        self.assertEqual(value_plan["confidence"], 1.0)


if __name__ == "__main__":
    unittest.main()
