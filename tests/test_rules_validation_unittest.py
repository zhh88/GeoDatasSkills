# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from geodataskills.contracts import validate_rule_profile_dict
from geodataskills.errors import RuleValidationError
from geodataskills.rules import RuleProfile

ROOT = Path(__file__).resolve().parents[1]


class StrictRuleValidationTests(unittest.TestCase):
    def test_valid_rule_profile_with_quality_gate_round_trips(self) -> None:
        raw = {
            "schema_version": "1.0",
            "fields": {"x": "lng", "y": "lat"},
            "quality_gate": {"max_invalid_ratio": 0.25, "fail_on_violation": True, "require_unique_ids": True},
        }
        profile = RuleProfile.from_dict(raw)
        self.assertEqual(profile.quality_gate.max_invalid_ratio, 0.25)
        self.assertTrue(profile.quality_gate.fail_on_violation)
        self.assertEqual(profile.to_dict()["quality_gate"]["max_invalid_ratio"], 0.25)
        self.assertEqual(validate_rule_profile_dict(raw), [])

    def test_unknown_fields_and_wrong_types_report_structured_errors(self) -> None:
        with self.assertRaises(RuleValidationError) as ctx:
            RuleProfile.from_dict({"fields": {"x": 3}, "filds": {"x": "lng"}})
        error = ctx.exception
        self.assertEqual(error.code, "E_RULE_INVALID")
        paths = {item["path"] for item in error.errors}
        self.assertIn("$.fields.x", paths)
        self.assertIn("$.filds", paths)
        self.assertTrue(error.to_dict()["errors"])

    def test_invalid_enum_and_gate_threshold_are_rejected(self) -> None:
        errors = validate_rule_profile_dict(
            {"filters": [{"field": "risk", "op": "between"}], "quality_gate": {"max_invalid_ratio": 2}}
        )
        paths = {item["path"] for item in errors}
        self.assertIn("$.filters[0].op", paths)
        self.assertIn("$.quality_gate.max_invalid_ratio", paths)

    def test_planner_draft_rules_pass_strict_schema(self) -> None:
        from geodataskills.planner import plan_rules

        plan = plan_rules(ROOT / "examples" / "sample_points.csv", coordinate_system="EPSG:4326")
        self.assertEqual(validate_rule_profile_dict(plan["draft_rules"]), [])
        RuleProfile.from_dict(plan["draft_rules"])

    def test_cli_validate_rules_reports_errors_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad-rules.json"
            bad.write_text(json.dumps({"fields": {"x": 3}}), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "geodataskills", "validate-rules", str(bad)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
            )
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["valid"])
            self.assertEqual(payload["errors"][0]["path"], "$.fields.x")


if __name__ == "__main__":
    unittest.main()
