# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

import json
from pathlib import Path
import tempfile
import unittest

from geodataskills import GeoDataIngestionSkill, __version__
from geodataskills.contracts import (
    available_schemas,
    export_schemas,
    json_schema_errors,
    load_schema,
    validate_dataset_dict,
)
from geodataskills.output import dataset_to_dict
from geodataskills.rules import OutputRules, RuleProfile
from geodataskills.versioning import MANIFEST_SCHEMA_VERSION, MODEL_SCHEMA_VERSION, RULE_SCHEMA_VERSION


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SOURCES = [
    "sample_points.csv",
    "sample_geojson.json",
    "sample_nested.json",
    "sample_polygon.wkt",
    "sample_track.gpx",
    "sample_trajectory.json",
    "sample_city.json",
    "sample_tileset.json",
]


class ContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = GeoDataIngestionSkill()

    def test_version_constants(self) -> None:
        self.assertEqual(__version__, "0.10.0")
        self.assertEqual(MODEL_SCHEMA_VERSION, "1.1")
        self.assertEqual(RULE_SCHEMA_VERSION, "1.0")
        self.assertEqual(MANIFEST_SCHEMA_VERSION, "1.0")

    def test_all_schema_files_load_and_export(self) -> None:
        self.assertEqual(available_schemas(), ["ingest-manifest-v1", "rule-profile-v1", "unified-dataset-v1"])
        for name in available_schemas():
            schema = load_schema(name)
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertIn("title", schema)
        with tempfile.TemporaryDirectory() as tmp:
            written = export_schemas(tmp)
            self.assertEqual(len(written), 3)
            for path in written:
                self.assertTrue(path.is_file())
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_rule_profile_roundtrip_and_version_check(self) -> None:
        raw = json.loads((ROOT / "examples" / "sample_rules.json").read_text(encoding="utf-8"))
        profile = RuleProfile.from_dict(raw)
        self.assertEqual(profile.schema_version, "1.0")
        payload = profile.to_dict()
        self.assertEqual(payload["schema_version"], "1.0")
        self.assertEqual(RuleProfile.from_dict(payload).to_dict(), payload)
        self.assertEqual(json_schema_errors(payload, "rule-profile-v1"), [])
        self.assertEqual(json_schema_errors(raw, "rule-profile-v1"), [])
        with self.assertRaises(ValueError):
            RuleProfile.from_dict({"schema_version": "2.0"})
        with self.assertRaises(ValueError):
            RuleProfile.from_dict({"schema_version": 1})

    def test_dataset_outputs_validate_for_all_examples_and_modes(self) -> None:
        for filename in EXAMPLE_SOURCES:
            dataset = self.skill.ingest(ROOT / "examples" / filename, coordinate_system="EPSG:4326", dataset_id=f"test-{filename}")
            self.assertEqual(dataset.schema_version, "1.1")
            for mode in ("standard", "compact", "full", "debug"):
                with self.subTest(example=filename, mode=mode):
                    exported = dataset_to_dict(dataset, OutputRules(mode=mode))
                    errors = json_schema_errors(exported, "unified-dataset-v1")
                    self.assertEqual(errors, [])
                    report = validate_dataset_dict(exported)
                    self.assertTrue(report["valid"], report["errors"])
                    self.assertTrue(report["json_schema_checked"])

    def test_structural_validation_reports_inconsistent_dataset(self) -> None:
        dataset = self.skill.ingest(ROOT / "examples" / "sample_points.csv", dataset_id="x")
        exported = dataset_to_dict(dataset)
        exported["statistics"]["object_count"] = 999
        del exported["objects"][0]["geometry"]
        report = validate_dataset_dict(exported)
        self.assertFalse(report["valid"])
        self.assertTrue(any("object_count" in error for error in report["errors"]))
        self.assertTrue(any("geometry.type" in error for error in report["errors"]))
        self.assertFalse(validate_dataset_dict([])["valid"])


if __name__ == "__main__":
    unittest.main()
