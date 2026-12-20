# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import unittest
from pathlib import Path

from geodataskills.evals import run_mapping_eval_file
from geodataskills.planner import plan_rules

ROOT = Path(__file__).resolve().parents[1]


class MappingEvalTests(unittest.TestCase):
    def test_mapping_benchmark_reports_accuracy_and_confidence_buckets(self) -> None:
        report = run_mapping_eval_file(ROOT / "evals" / "mapping_cases.json", repo_root=ROOT)
        self.assertEqual(report["total_cases"], 10)
        self.assertEqual(report["roles_evaluated"], 56)
        self.assertEqual(report["accuracy"], 1.0)
        self.assertEqual(report["incorrect"], 0)
        self.assertEqual(report["extra_mappings"], 0)
        self.assertEqual(report["passed_cases"], 10)
        self.assertIn("ge_0.9", report["by_confidence"])
        self.assertEqual(report["by_confidence"]["ge_0.9"]["accuracy"], 1.0)

    def test_short_alias_no_longer_matches_inside_unrelated_words(self) -> None:
        modalities = plan_rules(ROOT / "examples" / "sample_modalities.csv", coordinate_system="EPSG:4326")
        self.assertNotIn("y", modalities["draft_rules"]["fields"])
        geojson = plan_rules(ROOT / "examples" / "sample_geojson.json", coordinate_system="EPSG:4326")
        self.assertNotIn("y", geojson["draft_rules"]["fields"])
        self.assertEqual(geojson["draft_rules"]["fields"]["value"], "risk")


if __name__ == "__main__":
    unittest.main()
