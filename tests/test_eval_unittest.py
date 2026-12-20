# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from pathlib import Path
import unittest

from geodataskills.evals import compare_expectation, run_eval_file


ROOT = Path(__file__).resolve().parents[1]


class GoldenEvalTests(unittest.TestCase):
    def test_public_golden_cases_all_pass(self) -> None:
        report = run_eval_file(ROOT / "evals" / "cases.json", repo_root=ROOT)
        failures = [result for result in report["results"] if not result["passed"]]
        self.assertEqual(failures, [], failures)
        self.assertGreaterEqual(report["passed"], 15)

    def test_expectation_comparison_semantics(self) -> None:
        actual = {"count": 3, "types": {"point": 2, "line": 1}, "items": ["a", "b"]}
        self.assertEqual(compare_expectation({"count": 3, "types": {"point": 2}, "items": ["a"]}, actual), [])
        self.assertTrue(compare_expectation({"count": 4}, actual))
        self.assertTrue(compare_expectation({"types": {"polygon": 1}}, actual))
        self.assertTrue(compare_expectation({"items": ["c"]}, actual))


if __name__ == "__main__":
    unittest.main()
