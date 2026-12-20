# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from geodataskills.cli import main


ROOT = Path(__file__).resolve().parents[1]
POINTS = str(ROOT / "examples" / "sample_points.csv")


def _run(argv: list[str]) -> tuple[int, str]:
    buffer = io.StringIO()
    exit_code = 0
    with contextlib.redirect_stdout(buffer):
        try:
            main(argv)
        except SystemExit as exc:
            exit_code = int(exc.code or 0)
    return exit_code, buffer.getvalue()


class CliWorkflowTests(unittest.TestCase):
    def test_inspect_and_plan_emit_json(self) -> None:
        code, output = _run(["inspect", POINTS, "--coordinate-system", "EPSG:4326"])
        self.assertEqual(code, 0)
        report = json.loads(output)
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(report["source_type"], "csv")

        code, output = _run(["plan", POINTS, "--coordinate-system", "EPSG:4326"])
        self.assertEqual(code, 0)
        plan = json.loads(output)
        self.assertEqual(plan["draft_rules"]["fields"]["x"], "lng")
        self.assertEqual(plan["needs_confirmation"], [])

    def test_schemas_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, output = _run(["schemas", "--out", tmp])
            self.assertEqual(code, 0)
            payload = json.loads(output)
            self.assertEqual(len(payload["exported"]), 3)
            self.assertTrue((Path(tmp) / "unified-dataset-v1.schema.json").is_file())

    def test_apply_creates_job_dir_and_validates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp) / "job"
            code, output = _run(
                ["apply", POINTS, "--out-dir", str(job), "--dataset-id", "cli-job", "--coordinate-system", "EPSG:4326"]
            )
            self.assertEqual(code, 0)
            summary = json.loads(output)
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["objects"], 3)
            for name in ("dataset.json", "report.html", "manifest.json"):
                self.assertTrue((job / name).is_file(), name)

            code, output = _run(["validate", str(job / "dataset.json"), "--manifest", str(job / "manifest.json")])
            self.assertEqual(code, 0)
            validation = json.loads(output)
            self.assertTrue(validation["valid"], validation["errors"])
            self.assertTrue(validation["manifest"]["valid"])

            dataset = json.loads((job / "dataset.json").read_text(encoding="utf-8"))
            dataset["objects"][0]["attributes"]["risk"] = "0"
            (job / "tampered.json").write_text(json.dumps(dataset), encoding="utf-8")
            code, output = _run(["validate", str(job / "tampered.json"), "--manifest", str(job / "manifest.json")])
            self.assertEqual(code, 1)
            self.assertFalse(json.loads(output)["valid"])

    def test_batch_subcommand_preflight_and_apply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, output = _run(["batch", str(ROOT / "examples" / "sample_batch.json"), "--out-dir", tmp])
            self.assertEqual(code, 0)
            report = json.loads(output)
            self.assertEqual(report["summary"]["ready"], 3)
            self.assertEqual(report["summary"]["needs_review"], 1)
            self.assertTrue((Path(tmp) / "batch_report.json").is_file())

            applied_dir = Path(tmp) / "applied"
            code, output = _run(
                ["batch", str(ROOT / "examples" / "sample_batch.json"), "--out-dir", str(applied_dir), "--apply"]
            )
            self.assertEqual(code, 0)
            applied = json.loads(output)
            self.assertEqual(applied["summary"]["applied"], 3)
            self.assertEqual(applied["summary"]["needs_review"], 1)

    def test_legacy_command_writes_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dataset.json"
            manifest = Path(tmp) / "manifest.json"
            code, output = _run([POINTS, "--out", str(out), "--manifest", str(manifest), "--dataset-id", "legacy"])
            self.assertEqual(code, 0)
            self.assertTrue(out.is_file())
            loaded = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(loaded["dataset_id"], "legacy")
            self.assertFalse(loaded["rules"]["provided"])


if __name__ == "__main__":
    unittest.main()
