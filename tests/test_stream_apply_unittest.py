# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from geodataskills.contracts import validate_dataset_dict, validate_manifest_dict
from geodataskills.jobs import apply_job
from geodataskills.stream_apply import stream_apply_csv

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "sample_points.csv"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _strip_imported_at(dataset: dict) -> dict:
    for obj in dataset.get("objects", []):
        source = obj.get("source")
        if isinstance(source, dict):
            source.pop("imported_at", None)
    return dataset


class StreamApplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_stream_output_matches_normal_apply_for_same_rules(self) -> None:
        rules = {"schema_version": "1.0", "fields": {"x": "lng", "y": "lat"}}
        normal = apply_job(SOURCE, self.root / "normal", rules=rules, coordinate_system="EPSG:4326", dataset_id="parity-1", html=False)
        stream = stream_apply_csv(SOURCE, self.root / "stream", rules=rules, coordinate_system="EPSG:4326", dataset_id="parity-1", rules_provided=True)
        normal_manifest = _load(self.root / "normal" / "manifest.json")
        stream_manifest = _load(self.root / "stream" / "manifest.json")
        self.assertEqual(normal["status"], stream["status"])
        self.assertEqual(normal_manifest["output"]["content_sha256"], stream_manifest["output"]["content_sha256"])
        normal_dataset = _strip_imported_at(_load(self.root / "normal" / "dataset.json"))
        stream_dataset = _strip_imported_at(_load(self.root / "stream" / "dataset.json"))
        self.assertEqual(normal_dataset, stream_dataset)
        self.assertTrue(validate_dataset_dict(stream_dataset)["valid"])
        self.assertTrue(validate_manifest_dict(stream_manifest)["valid"])
        self.assertEqual(stream["objects"], 3)
        self.assertTrue(stream["streamed"])
        self.assertEqual(len((self.root / "stream" / "objects.ndjson").read_text(encoding="utf-8").splitlines()), 3)
        self.assertEqual(_load(self.root / "stream" / "stream.json")["format"], "geodataskills.stream-dataset")

    def test_crs_and_compact_mode_parity(self) -> None:
        rules = {
            "schema_version": "1.0",
            "fields": {"x": "lng", "y": "lat"},
            "crs": {"source": "EPSG:4326", "target": "EPSG:3857"},
        }
        apply_job(SOURCE, self.root / "normal", rules=rules, dataset_id="crs-1", output_mode="compact", html=False)
        stream_apply_csv(SOURCE, self.root / "stream", rules=rules, dataset_id="crs-1", output_mode="compact", rules_provided=True)
        a = _load(self.root / "normal" / "manifest.json")["output"]["content_sha256"]
        b = _load(self.root / "stream" / "manifest.json")["output"]["content_sha256"]
        self.assertEqual(a, b)
        dataset = _load(self.root / "stream" / "dataset.json")
        self.assertEqual(dataset["objects"][0]["geometry"]["spatial_ref"], "EPSG:3857")
        self.assertNotIn("source", dataset["objects"][0])
        self.assertTrue(dataset["report"]["quality_gate"]["passed"])

    def test_report_events_are_bounded_and_a_truncation_event_is_emitted(self) -> None:
        csv_path = self.root / "missing.csv"
        csv_path.write_text("id,lng,lat\n" + "".join(f"R{i},,\n" for i in range(1200)), encoding="utf-8")
        rules = {"schema_version": "1.0", "validation": {"required": ["x", "y"]}}
        summary = stream_apply_csv(csv_path, self.root / "job", rules=rules, coordinate_system="EPSG:4326", dataset_id="cap-test")
        self.assertEqual(summary["objects"], 1200)
        self.assertGreater(summary["report_events_truncated"], 0)
        dataset = _load(self.root / "job" / "dataset.json")
        events = dataset["report"]["events"]
        self.assertLessEqual(len(events), 501)
        self.assertEqual(events[-1]["code"], "events_truncated")
        self.assertEqual(dataset["statistics"]["invalid_count"], 1200)
        self.assertEqual(dataset["report"]["input_count"], 1200)
        self.assertTrue(validate_dataset_dict(dataset)["valid"])

    def test_gate_failed_status_is_reported_and_artifacts_kept(self) -> None:
        csv_path = self.root / "dups.csv"
        csv_path.write_text("id,lng,lat\nA,120,30\nA,121,31\nB,122,32\n", encoding="utf-8")
        rules = {"schema_version": "1.0", "quality_gate": {"max_invalid_ratio": 0, "fail_on_violation": True}}
        summary = stream_apply_csv(csv_path, self.root / "job", rules=rules, coordinate_system="EPSG:4326", dataset_id="gate-stream")
        self.assertEqual(summary["status"], "gate_failed")
        self.assertIn("unique_ids", summary["quality_gate"]["failed_checks"])
        for name in ("dataset.json", "objects.ndjson", "manifest.json", "rules.json", "stream.json"):
            self.assertTrue((self.root / "job" / name).is_file(), name)
        manifest = _load(self.root / "job" / "manifest.json")
        self.assertFalse(manifest["output"]["quality_gate"]["passed"])

    def test_unsupported_modality_bindings_fail_clearly(self) -> None:
        rules = {"schema_version": "1.0", "modality_bindings": [{"source": "photos.csv"}]}
        with self.assertRaises(NotImplementedError):
            stream_apply_csv(SOURCE, self.root / "job", rules=rules, coordinate_system="EPSG:4326")

    def test_cli_stream_apply(self) -> None:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run(
            [sys.executable, "-m", "geodataskills", "stream-apply", str(SOURCE), "--out-dir", str(self.root / "cli"), "--coordinate-system", "EPSG:4326"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1000:])
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["streamed"])
        self.assertEqual(payload["objects"], 3)


if __name__ == "__main__":
    unittest.main()
