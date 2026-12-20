# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Reusable job execution: ingest -> export dataset/report -> manifest + rules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .manifest import build_manifest, write_manifest
from .rules import RuleProfile
from .skill import GeoDataIngestionSkill


def apply_job(
    source: Any,
    out_dir: str | Path,
    *,
    rules: RuleProfile | dict[str, Any] | None = None,
    coordinate_system: str | None = None,
    dataset_id: str | None = None,
    output_mode: str | None = None,
    html: bool = True,
    rules_provided: bool | None = None,
) -> dict[str, Any]:
    """Run one ingestion job and write its artifacts into *out_dir*.

    Artifacts: ``dataset.json``, ``rules.json`` (effective rules),
    ``manifest.json`` and optionally ``report.html``.
    """

    raw_rules: dict[str, Any] | None
    if isinstance(rules, RuleProfile):
        profile = rules
        raw_rules = rules.to_dict()
    elif isinstance(rules, dict):
        raw_rules = rules
        profile = RuleProfile.from_dict(raw_rules)
    else:
        raw_rules = None
        profile = RuleProfile()
    if output_mode:
        profile.output.mode = output_mode

    skill = GeoDataIngestionSkill()
    dataset = skill.ingest(
        source,
        coordinate_system=coordinate_system,
        dataset_id=dataset_id,
        rules=profile,
    )

    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    dataset_path = target / "dataset.json"
    skill.export_json(dataset, dataset_path, pretty=True, output=profile.output)
    artifacts: dict[str, str] = {"dataset": str(dataset_path)}

    rules_path = target / "rules.json"
    rules_path.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    artifacts["rules"] = str(rules_path)

    if html:
        report_path = target / "report.html"
        skill.export_html_report(dataset, report_path)
        artifacts["report"] = str(report_path)

    manifest = build_manifest(
        dataset,
        source=source,
        rules=profile,
        output_rules=profile.output,
        rules_provided=raw_rules is not None if rules_provided is None else rules_provided,
        output_path=dataset_path,
    )
    manifest_path = write_manifest(manifest, target / "manifest.json")
    artifacts["manifest"] = str(manifest_path)

    request_payload = {
        "source": str(Path(source).resolve()) if isinstance(source, (str, Path)) else source,
        "coordinate_system": coordinate_system,
        "dataset_id": dataset.dataset_id,
        "output_mode": output_mode,
        "html": bool(html),
        "rules_provided": raw_rules is not None if rules_provided is None else rules_provided,
        "rules_path": str(rules_path),
        "request_version": "1.0",
    }
    request_path = target / "job.json"
    request_path.write_text(json.dumps(request_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    artifacts["request"] = str(request_path)

    gate = getattr(dataset.report, "quality_gate", None) if dataset.report is not None else None
    status = "gate_failed" if gate and gate.get("enforced") and not gate.get("passed") else "ok"
    return {
        "status": status,
        "job_dir": str(target),
        "artifacts": artifacts,
        "dataset_id": dataset.dataset_id,
        "objects": len(dataset.objects),
        "invalid_objects": manifest["output"]["invalid_objects"],
        "quality_warnings": manifest["output"]["warnings"],
        "quality_gate": gate,
    }
