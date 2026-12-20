# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .batch import load_batch_spec, run_batch
from .contracts import export_schemas, validate_dataset_dict, validate_rule_profile_dict
from .jobs import apply_job
from .manifest import build_manifest, verify_manifest, write_manifest
from .output import dataset_to_dict
from .planner import inspect_source, plan_rules
from .provenance import diff_jobs, replay_job
from .rules import RuleProfile
from .skill import GeoDataIngestionSkill
from .stream_apply import stream_apply_csv
from .versioning import __version__

SUBCOMMANDS = {"inspect", "plan", "apply", "stream-apply", "validate", "validate-rules", "replay", "diff", "schemas", "batch"}


def _load_rules(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _print(payload: Any, pretty: bool = False) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2 if pretty else None))


def _dataset_warning_count(dataset: Any) -> int:
    return sum(len(obj.quality.warnings) for obj in dataset.objects if obj.quality is not None)


def _run_subcommand(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="geodataskills", description="Agent-friendly GeoDatasSkills workflows.")
    parser.add_argument("--version", action="version", version=f"geodataskills {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    inspect_parser = sub.add_parser("inspect", help="Summarise a source: schema, candidate mappings, warnings.")
    inspect_parser.add_argument("source")
    inspect_parser.add_argument("--sample", type=int, default=3, help="Number of sample rows to include (default 3).")
    inspect_parser.add_argument("--coordinate-system", default=None)
    inspect_parser.add_argument("--pretty", action="store_true")

    plan_parser = sub.add_parser("plan", help="Propose a RuleProfile draft with confidence and evidence.")
    plan_parser.add_argument("source")
    plan_parser.add_argument("--rules", default=None, help="Optional base rule profile JSON.")
    plan_parser.add_argument("--coordinate-system", default=None)
    plan_parser.add_argument("--sample", type=int, default=3)
    plan_parser.add_argument("--pretty", action="store_true")

    apply_parser = sub.add_parser("apply", help="Run deterministic ingestion into a job directory.")
    apply_parser.add_argument("source")
    apply_parser.add_argument("--out-dir", required=True)
    apply_parser.add_argument("--rules", default=None)
    apply_parser.add_argument("--coordinate-system", default=None)
    apply_parser.add_argument("--dataset-id", default=None)
    apply_parser.add_argument("--output-mode", default=None, choices=["compact", "standard", "full", "debug"])
    apply_parser.add_argument("--no-html", action="store_true", help="Skip the standalone HTML report.")
    apply_parser.add_argument("--pretty", action="store_true")

    stream_parser = sub.add_parser(
        "stream-apply",
        help="Bounded-memory apply for large CSV/TSV files (writes objects.ndjson + dataset.json + manifest).",
    )
    stream_parser.add_argument("source")
    stream_parser.add_argument("--out-dir", required=True)
    stream_parser.add_argument("--rules", default=None)
    stream_parser.add_argument("--coordinate-system", default=None)
    stream_parser.add_argument("--dataset-id", default=None)
    stream_parser.add_argument("--output-mode", default=None, choices=["compact", "standard", "full"])
    stream_parser.add_argument("--pretty", action="store_true")

    validate_parser = sub.add_parser("validate", help="Validate a dataset export (and optionally its manifest).")
    validate_parser.add_argument("dataset")
    validate_parser.add_argument("--manifest", default=None)
    validate_parser.add_argument("--pretty", action="store_true")

    validate_rules_parser = sub.add_parser("validate-rules", help="Validate a RuleProfile JSON with structured errors.")
    validate_rules_parser.add_argument("rules")
    validate_rules_parser.add_argument("--pretty", action="store_true")

    replay_parser = sub.add_parser("replay", help="Re-run a saved job from job.json + rules.json and compare content hashes.")
    replay_parser.add_argument("job_dir")
    replay_parser.add_argument("--out-dir", default=None, help="Keep replay artifacts here (default: temporary directory).")
    replay_parser.add_argument("--pretty", action="store_true")

    diff_parser = sub.add_parser("diff", help="Diff two job directories at object level.")
    diff_parser.add_argument("left")
    diff_parser.add_argument("right")
    diff_parser.add_argument("--limit", type=int, default=50)
    diff_parser.add_argument("--pretty", action="store_true")

    schemas_parser = sub.add_parser("schemas", help="Export the versioned JSON Schema contracts.")
    schemas_parser.add_argument("--out", required=True)
    schemas_parser.add_argument("--pretty", action="store_true")

    batch_parser = sub.add_parser("batch", help="Plan (and optionally apply) many sources deterministically.")
    batch_parser.add_argument("batch", help="Batch manifest JSON or a directory of source files.")
    batch_parser.add_argument("--out-dir", required=True)
    batch_parser.add_argument("--coordinate-system", default=None)
    batch_parser.add_argument(
        "--base-dir",
        default=None,
        help="Directory used to resolve relative source/rules paths (default: the batch manifest's directory).",
    )
    batch_parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply only sources whose plans have no needs_confirmation items; the rest stay in review.",
    )
    batch_parser.add_argument("--pretty", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "inspect":
        _print(inspect_source(args.source, sample_size=args.sample, coordinate_system=args.coordinate_system), args.pretty)
        return

    if args.command == "plan":
        raw_rules = _load_rules(args.rules) if args.rules else None
        _print(
            plan_rules(args.source, rules=raw_rules, coordinate_system=args.coordinate_system, sample_size=args.sample),
            args.pretty,
        )
        return

    if args.command == "apply":
        raw_rules = _load_rules(args.rules) if args.rules else None
        summary = apply_job(
            args.source,
            args.out_dir,
            rules=raw_rules,
            coordinate_system=args.coordinate_system,
            dataset_id=args.dataset_id,
            output_mode=args.output_mode,
            html=not args.no_html,
            rules_provided=raw_rules is not None,
        )
        _print(summary, args.pretty)
        if summary.get("status") == "gate_failed":
            print("quality gate failed: " + ", ".join((summary.get("quality_gate") or {}).get("failed_checks") or []), file=sys.stderr)
            raise SystemExit(2)
        return

    if args.command == "batch":
        spec, base_dir = load_batch_spec(args.batch)
        report = run_batch(
            spec,
            args.out_dir,
            base_dir=args.base_dir or base_dir,
            coordinate_system=args.coordinate_system,
            apply=args.apply,
        )
        _print(report, args.pretty)
        return

    if args.command == "stream-apply":
        raw_rules = _load_rules(args.rules) if args.rules else None
        summary = stream_apply_csv(
            args.source,
            args.out_dir,
            rules=raw_rules,
            coordinate_system=args.coordinate_system,
            dataset_id=args.dataset_id,
            output_mode=args.output_mode,
            rules_provided=raw_rules is not None,
        )
        _print(summary, args.pretty)
        if summary.get("status") == "gate_failed":
            print("quality gate failed: " + ", ".join((summary.get("quality_gate") or {}).get("failed_checks") or []), file=sys.stderr)
            raise SystemExit(2)
        return

    if args.command == "validate":
        dataset_dict = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
        result = validate_dataset_dict(dataset_dict)
        if args.manifest:
            manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            verification = verify_manifest(manifest, dataset_dict)
            result["manifest"] = verification
            if not verification["valid"]:
                result["valid"] = False
                result["errors"].append("manifest output.content_sha256 does not match the dataset content")
        _print(result, args.pretty)
        if not result["valid"]:
            raise SystemExit(1)
        return

    if args.command == "validate-rules":
        raw = json.loads(Path(args.rules).read_text(encoding="utf-8"))
        errors = validate_rule_profile_dict(raw)
        result = {
            "valid": not errors,
            "rule_schema_version": raw.get("schema_version") if isinstance(raw, dict) else None,
            "errors": errors,
        }
        _print(result, args.pretty)
        if errors:
            raise SystemExit(1)
        return

    if args.command == "replay":
        result = replay_job(args.job_dir, out_dir=args.out_dir)
        _print(result, args.pretty)
        if not result.get("match"):
            raise SystemExit(1)
        return

    if args.command == "diff":
        result = diff_jobs(args.left, args.right, limit=args.limit)
        _print(result, args.pretty)
        return

    if args.command == "schemas":
        written = export_schemas(args.out)
        _print({"exported": [str(path) for path in written]}, args.pretty)
        return


def _build_legacy_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert spatial/multimodal/spatiotemporal data into a unified data model.",
        epilog="Agent-oriented subcommands: inspect, plan, apply, validate, schemas. Run 'geodataskills <command> --help'.",
    )
    parser.add_argument("--version", action="version", version=f"geodataskills {__version__}")
    parser.add_argument("source", help="Input CSV, TSV, JSON, GeoJSON, image, video, or text path.")
    parser.add_argument("--out", help="Write unified dataset JSON to this path.")
    parser.add_argument("--html-report", help="Write standalone HTML visualization report to this path.")
    parser.add_argument("--coordinate-system", default=None, help="Coordinate reference label, e.g. EPSG:4326.")
    parser.add_argument("--dataset-id", default=None, help="Optional dataset id.")
    parser.add_argument("--rules", default=None, help="Optional JSON rule profile path.")
    parser.add_argument("--output-mode", default=None, choices=["compact", "standard", "full", "debug"], help="Output shape.")
    parser.add_argument("--manifest", default=None, help="Write an Ingest Manifest v1 JSON (hashes + engine version) to this path.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON to stdout.")
    return parser


def _run_legacy(argv: list[str]) -> None:
    args = _build_legacy_parser().parse_args(argv)

    skill = GeoDataIngestionSkill()
    raw_rules = _load_rules(args.rules) if args.rules else None
    profile = RuleProfile.from_dict(raw_rules)
    if args.output_mode:
        profile.output.mode = args.output_mode
    dataset = skill.ingest(
        args.source,
        coordinate_system=args.coordinate_system,
        dataset_id=args.dataset_id,
        rules=profile,
    )
    output_rules = profile.output

    if args.out:
        skill.export_json(dataset, args.out, pretty=True, output=output_rules)
        print(args.out)

    if args.manifest:
        manifest = build_manifest(
            dataset,
            source=args.source,
            rules=profile,
            output_rules=output_rules,
            rules_provided=raw_rules is not None,
            output_path=args.out,
        )
        write_manifest(manifest, args.manifest)
        print(args.manifest)

    if args.html_report:
        skill.export_html_report(dataset, args.html_report)
        print(args.html_report)
        if args.out:
            return

    print(json.dumps(dataset_to_dict(dataset, output_rules), ensure_ascii=False, indent=2 if args.pretty else None))


def main(argv: list[str] | None = None) -> None:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] in SUBCOMMANDS:
        _run_subcommand(raw_args)
        return
    _run_legacy(raw_args)


if __name__ == "__main__":
    main()
