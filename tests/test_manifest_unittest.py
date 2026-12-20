# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import copy
import json
from pathlib import Path
import tempfile
import unittest

from geodataskills import GeoDataIngestionSkill
from geodataskills.contracts import json_schema_errors, validate_manifest_dict
from geodataskills.manifest import (
    build_manifest,
    canonical_json_text,
    dataset_content_sha256,
    fingerprint_source,
    verify_manifest,
    write_manifest,
)
from geodataskills.output import dataset_to_dict


ROOT = Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()
        self.source = ROOT / "examples" / "sample_points.csv"
        self.rules = {"fields": {"x": "lng", "y": "lat", "value": "risk"}}

    def _run(self, **kwargs):
        dataset = self.skill.ingest(self.source, dataset_id="fixed-id", coordinate_system="EPSG:4326", rules=self.rules, **kwargs)
        return dataset

    def test_manifest_shape_and_verification(self) -> None:
        dataset = self._run()
        manifest = build_manifest(
            dataset,
            source=self.source,
            rules=self.rules,
            generated_at="2026-12-20T00:00:00Z",
        )
        self.assertEqual(manifest["manifest_version"], "1.0")
        self.assertEqual(manifest["engine"], {"name": "geodataskills", "version": "0.11.0"})
        self.assertEqual(manifest["dataset_id"], "fixed-id")
        self.assertEqual(manifest["output"]["objects"], 3)
        self.assertTrue(manifest["rules"]["provided"])
        self.assertEqual(len(manifest["input"]["sha256"]), 64)
        self.assertEqual(json_schema_errors(manifest, "ingest-manifest-v1"), [])
        self.assertTrue(validate_manifest_dict(manifest)["valid"])

        exported = dataset_to_dict(dataset)
        verification = verify_manifest(manifest, exported)
        self.assertTrue(verification["valid"])
        self.assertEqual(verification["actual"], dataset_content_sha256(exported))

        tampered = copy.deepcopy(exported)
        tampered["objects"][0]["attributes"]["risk"] = "0"
        self.assertFalse(verify_manifest(manifest, tampered)["valid"])

    def test_repeat_ingest_is_reproducible(self) -> None:
        first = self._run()
        second = self._run()
        first_manifest = build_manifest(first, source=self.source, rules=self.rules)
        second_manifest = build_manifest(second, source=self.source, rules=self.rules)
        first_manifest.pop("generated_at")
        second_manifest.pop("generated_at")
        self.assertEqual(first_manifest, second_manifest)
        # The imported_at wall-clock field legitimately differs between runs; the
        # reproducible content hash ignores it.
        self.assertEqual(
            dataset_content_sha256(dataset_to_dict(first)),
            dataset_content_sha256(dataset_to_dict(second)),
        )

    def test_volatile_imported_at_is_excluded_from_content_hash(self) -> None:
        dataset = self._run()
        exported = dataset_to_dict(dataset)
        baseline = dataset_content_sha256(exported)
        exported["objects"][0]["source"]["imported_at"] = 1234567890
        self.assertEqual(dataset_content_sha256(exported), baseline)
        manifest = build_manifest(dataset, source=self.source, rules=self.rules)
        self.assertTrue(verify_manifest(manifest, exported)["valid"])

    def test_rules_and_input_change_hashes(self) -> None:
        dataset = self._run()
        base = build_manifest(dataset, source=self.source, rules=self.rules)
        different_rules = build_manifest(dataset, source=self.source, rules={"fields": {"x": "lng", "y": "lat", "value": "height"}})
        self.assertNotEqual(base["rules"]["sha256"], different_rules["rules"]["sha256"])
        inline_a = build_manifest(dataset, source=[{"a": 1}], rules=self.rules)
        inline_b = build_manifest(dataset, source=[{"a": 1}], rules=self.rules)
        inline_c = build_manifest(dataset, source=[{"a": 2}], rules=self.rules)
        self.assertEqual(inline_a["input"]["sha256"], inline_b["input"]["sha256"])
        self.assertNotEqual(inline_a["input"]["sha256"], inline_c["input"]["sha256"])
        self.assertEqual(inline_a["input"]["kind"], "inline")
        file_fp = fingerprint_source(self.source)
        self.assertEqual(file_fp["kind"], "file")
        self.assertEqual(len(file_fp["sha256"]), 64)

    def test_manifest_write(self) -> None:
        dataset = self._run()
        manifest = build_manifest(dataset, source=self.source, rules=self.rules, output_rules=None)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_manifest(manifest, Path(tmp) / "manifest.json")
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["dataset_id"], "fixed-id")
            self.assertTrue(validate_manifest_dict(loaded)["valid"])


if __name__ == "__main__":
    unittest.main()
