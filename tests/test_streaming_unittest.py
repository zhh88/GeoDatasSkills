# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from geodataskills.contracts import validate_dataset_dict
from geodataskills.jobs import apply_job
from geodataskills.planner import inspect_source, plan_rules

ROOT = Path(__file__).resolve().parents[1]


class StreamingPlanningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.large = self.root / "large.csv"
        lines = ["id,lng,lat,risk,type,time"]
        for index in range(2500):
            lines.append(f"P{index:05d},{120 + index * 0.00001:.5f},{30 + index * 0.00001:.5f},{index % 100},zone-{index % 3},2026-06-20 10:00:00")
        self.large.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_inspect_scans_all_rows_but_keeps_bounded_sample(self) -> None:
        report = inspect_source(self.large)
        self.assertTrue(report["streamed"])
        self.assertTrue(report["sampled"])
        self.assertEqual(report["record_count"], 2500)
        self.assertEqual(report["analyzed_records"], 2000)
        self.assertEqual(report["schema"]["total_records"], 2500)
        self.assertEqual(len(report["sample_rows"]), 3)
        self.assertEqual(report["inferred_mapping"]["x"], "lng")
        self.assertEqual(report["inferred_mapping"]["y"], "lat")
        x_evidence = next(item for item in report["mapping_evidence"] if item["role"] == "x")
        self.assertEqual(x_evidence["confidence"], 0.95)

    def test_plan_uses_streaming_sample(self) -> None:
        plan = plan_rules(self.large, coordinate_system="EPSG:4326")
        self.assertTrue(plan["streamed"])
        self.assertEqual(plan["analyzed_records"], 2000)
        self.assertEqual(plan["draft_rules"]["fields"]["x"], "lng")
        self.assertEqual(plan["draft_rules"]["fields"]["y"], "lat")
        self.assertEqual(plan["needs_confirmation"], [])

    def test_small_csv_is_not_marked_sampled(self) -> None:
        report = inspect_source(ROOT / "examples" / "sample_points.csv")
        self.assertTrue(report["streamed"])
        self.assertFalse(report["sampled"])
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(report["analyzed_records"], 3)

    def test_apply_output_with_lineage_and_gate_still_validates(self) -> None:
        summary = apply_job(
            self.large,
            self.root / "job",
            coordinate_system="EPSG:4326",
            dataset_id="stream-apply",
            html=False,
        )
        self.assertEqual(summary["objects"], 2500)
        dataset = __import__("json").loads((self.root / "job" / "dataset.json").read_text(encoding="utf-8"))
        self.assertTrue(validate_dataset_dict(dataset)["valid"])
        self.assertEqual(dataset["objects"][2499]["lineage"]["source_row"], 2499)


if __name__ == "__main__":
    unittest.main()
