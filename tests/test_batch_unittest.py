# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import json
from pathlib import Path
import tempfile
import unittest

from geodataskills.batch import load_batch_spec, run_batch


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
BATCH_SPEC = EXAMPLES / "sample_batch.json"


class BatchTests(unittest.TestCase):
    def _spec(self):
        spec, base = load_batch_spec(BATCH_SPEC)
        self.assertEqual(base, EXAMPLES.resolve())
        return spec, base

    def test_preflight_plans_every_source_without_applying(self) -> None:
        spec, base = self._spec()
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(spec, tmp, base_dir=base)
            self.assertEqual(report["applied"], False)
            self.assertEqual(
                report["summary"],
                {"sources": 4, "applied": 0, "ready": 3, "needs_review": 1, "failed": 0},
            )
            by_id = {item["id"]: item for item in report["sources"]}
            self.assertEqual(by_id["points"]["status"], "ready")
            self.assertEqual(by_id["geojson"]["status"], "ready")
            self.assertEqual(by_id["gaps"]["status"], "ready")
            self.assertEqual(by_id["cityjson"]["status"], "needs_review")
            self.assertIn("coordinates", by_id["cityjson"]["needs_confirmation"])
            self.assertTrue((Path(tmp) / "batch_report.json").is_file())
            for source_id in ("points", "geojson", "gaps", "cityjson"):
                plan = json.loads((Path(tmp) / source_id / "plan.json").read_text(encoding="utf-8"))
                self.assertEqual(plan["plan_version"], "1.0")
            self.assertFalse((Path(tmp) / "points" / "job").exists())

    def test_apply_runs_only_unambiguous_sources(self) -> None:
        spec, base = self._spec()
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(spec, tmp, base_dir=base, apply=True)
            self.assertEqual(
                report["summary"],
                {"sources": 4, "applied": 3, "ready": 0, "needs_review": 1, "failed": 0},
            )
            by_id = {item["id"]: item for item in report["sources"]}
            self.assertEqual(by_id["points"]["status"], "applied")
            self.assertEqual(by_id["points"]["objects"], 3)
            self.assertTrue(by_id["points"]["validation"]["valid"])
            self.assertTrue((Path(tmp) / "points" / "job" / "dataset.json").is_file())
            self.assertTrue((Path(tmp) / "points" / "job" / "manifest.json").is_file())
            self.assertTrue((Path(tmp) / "geojson" / "job" / "dataset.json").is_file())
            self.assertFalse((Path(tmp) / "cityjson" / "job").exists())
            self.assertEqual(by_id["cityjson"]["status"], "needs_review")

    def test_without_crs_sources_stay_in_review(self) -> None:
        spec = {
            "batch_id": "no-crs",
            "sources": [{"id": "points", "source": str(EXAMPLES / "sample_points.csv")}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(spec, tmp, apply=True)
            self.assertEqual(report["summary"]["needs_review"], 1)
            self.assertEqual(report["summary"]["applied"], 0)
            source = report["sources"][0]
            self.assertIn("crs", source["needs_confirmation"])
            self.assertFalse((Path(tmp) / "points" / "job").exists())

    def test_entry_rules_are_respected(self) -> None:
        spec = {
            "batch_id": "filtered",
            "coordinate_system": "EPSG:4326",
            "sources": [
                {
                    "id": "points",
                    "source": str(EXAMPLES / "sample_points.csv"),
                    "rules": {"filters": [{"field": "risk", "op": "gte", "value": 70}]},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            report = run_batch(spec, tmp, apply=True)
            source = report["sources"][0]
            self.assertEqual(source["status"], "applied")
            self.assertEqual(source["objects"], 2)
            rules = json.loads((Path(tmp) / "points" / "job" / "rules.json").read_text(encoding="utf-8"))
            self.assertEqual(rules["filters"][0]["field"], "risk")
            self.assertEqual(rules["fields"]["x"], "lng")

    def test_directory_input_becomes_batch_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            batch_dir = Path(tmp) / "incoming"
            batch_dir.mkdir()
            (batch_dir / "one.csv").write_text("id,lng,lat\nA,120.1,30.2\n", encoding="utf-8")
            (batch_dir / "ignore.txt").write_text("not spatial", encoding="utf-8")
            spec, base = load_batch_spec(batch_dir)
            self.assertEqual(base, batch_dir.resolve())
            self.assertEqual(len(spec["sources"]), 1)
            self.assertEqual(spec["sources"][0]["id"], "one")
            report = run_batch(spec, Path(tmp) / "out", base_dir=base)
            self.assertEqual(report["summary"]["needs_review"], 1)


if __name__ == "__main__":
    unittest.main()
