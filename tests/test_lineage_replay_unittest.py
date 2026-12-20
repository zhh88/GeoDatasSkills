# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from geodataskills.jobs import apply_job
from geodataskills.provenance import diff_jobs, replay_job

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "sample_points.csv"


class LineageReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _apply(self, name: str, rules: dict | None = None, dataset_id: str = "lineage-test") -> Path:
        target = self.root / name
        apply_job(
            SOURCE,
            target,
            rules=rules or {"schema_version": "1.0", "fields": {"x": "lng", "y": "lat"}},
            coordinate_system="EPSG:4326",
            dataset_id=dataset_id,
            html=False,
        )
        return target

    def test_objects_have_row_lineage_and_manifest_records_gate(self) -> None:
        job = self._apply("job")
        dataset = json.loads((job / "dataset.json").read_text(encoding="utf-8"))
        self.assertEqual([obj["lineage"]["source_row"] for obj in dataset["objects"]], [0, 1, 2])
        self.assertIn("field_mapping", dataset["objects"][0]["lineage"]["transforms"])
        self.assertIn("quality_gate", dataset["report"])
        self.assertTrue(dataset["report"]["quality_gate"]["passed"])
        manifest = json.loads((job / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["output"]["quality_gate"]["passed"], True)
        self.assertTrue((job / "job.json").is_file())
        request = json.loads((job / "job.json").read_text(encoding="utf-8"))
        self.assertEqual(request["dataset_id"], "lineage-test")

    def test_replay_matches_and_is_idempotent(self) -> None:
        job = self._apply("job")
        result = replay_job(job)
        self.assertTrue(result["match"])
        self.assertEqual(result["expected_content_sha256"], result["actual_content_sha256"])
        self.assertFalse((job / "replay").exists())
        # Replay into a preserved output directory, then diff against the original.
        replayed = self.root / "replayed"
        preserved = replay_job(job, out_dir=replayed)
        self.assertTrue(preserved["match"])
        diff = diff_jobs(job, replayed)
        self.assertTrue(diff["manifest"]["content_equal"])
        self.assertTrue(diff["manifest"]["rules_equal"])
        self.assertTrue(diff["diff"]["identical"])

    def test_diff_detects_attribute_rule_change(self) -> None:
        base = self._apply("base")
        changed = self._apply(
            "changed",
            rules={
                "schema_version": "1.0",
                "fields": {"x": "lng", "y": "lat"},
                "attribute_exclude": ["risk"],
            },
        )
        diff = diff_jobs(base, changed)
        self.assertFalse(diff["manifest"]["content_equal"])
        self.assertFalse(diff["manifest"]["rules_equal"])
        self.assertFalse(diff["diff"]["identical"])
        self.assertEqual(diff["diff"]["counts"]["changed"], 3)
        self.assertTrue(all("attributes" in item["fields"] for item in diff["diff"]["changed"]))
        changed_objects = json.loads((changed / "dataset.json").read_text(encoding="utf-8"))["objects"]
        self.assertIn("attribute_projection", changed_objects[0]["lineage"]["transforms"])

    def test_replay_detects_tampered_expected_hash(self) -> None:
        job = self._apply("job")
        manifest_path = job / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["output"]["content_sha256"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertFalse(replay_job(job)["match"])


if __name__ == "__main__":
    unittest.main()
