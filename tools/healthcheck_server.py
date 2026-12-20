#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Local “免费多源数据接入体检” web entry.

Serves ``docs/checkup/index.html``, the committed demo assets and a small JSON
API that runs the real deterministic ``inspect_source`` + ``plan_rules`` on an
uploaded text sample. Everything stays on this machine.

Usage:
    python tools/healthcheck_server.py --port 8788
Then open http://127.0.0.1:8788/
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from geodataskills.planner import inspect_source, plan_rules  # noqa: E402

CHECKUP_DIR = ROOT / "docs" / "checkup"
ASSETS_DIR = ROOT / "docs" / "assets"
SAMPLES = {
    "sample_points.csv": ROOT / "examples" / "sample_points.csv",
    "sample_gaps.csv": ROOT / "examples" / "sample_gaps.csv",
    "sample_geojson.json": ROOT / "examples" / "sample_geojson.json",
    "sample_places.kml": ROOT / "examples" / "sample_places.kml",
}
ALLOWED_SUFFIXES = {".csv", ".tsv", ".json", ".geojson", ".wkt", ".gpx", ".kml", ".txt"}
MAX_UPLOAD_BYTES = 2_000_000
MAX_FIELDS = 80


def _trim_inspection(inspection: dict) -> dict:
    schema = inspection.get("schema") or {}
    fields = []
    for field in (schema.get("fields") or [])[:MAX_FIELDS]:
        fields.append(
            {
                "name": field.get("name"),
                "kind": field.get("kind"),
                "count": field.get("count"),
                "missing_count": field.get("missing_count"),
                "unique_count": field.get("unique_count"),
                "examples": field.get("examples", [])[:2],
            }
        )
    return {
        "source_type": inspection.get("source_type"),
        "record_count": inspection.get("record_count"),
        "nested_detected": inspection.get("nested_detected"),
        "metadata_only": inspection.get("metadata_only"),
        "warnings": inspection.get("warnings", []),
        "inferred_mapping": inspection.get("inferred_mapping", {}),
        "mapping_evidence": inspection.get("mapping_evidence", []),
        "schema_fields": fields,
        "schema_field_count": len(schema.get("fields") or []),
        "sample_rows": inspection.get("sample_rows", [])[:3],
        "adapter": inspection.get("adapter"),
    }


def _trim_plan(plan: dict) -> dict:
    return {
        "draft_rules": plan.get("draft_rules", {}),
        "field_plan": plan.get("field_plan", [])[:20],
        "needs_confirmation": plan.get("needs_confirmation", []),
        "warnings": plan.get("warnings", []),
        "assumptions": plan.get("assumptions", []),
    }


def healthcheck_bytes(filename: str, raw: bytes) -> tuple[int, dict]:
    name = Path(filename or "sample").name
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        return 400, {
            "ok": False,
            "error": "这个入口只支持文本样例：CSV / TSV / JSON / GeoJSON / WKT / GPX / KML / TXT。"
                     "GeoPackage、GeoTIFF、LAS/LAZ、Shapefile 等二进制格式请走人工体检通道。",
        }
    if not raw:
        return 400, {"ok": False, "error": "文件内容为空。"}
    if len(raw) > MAX_UPLOAD_BYTES:
        return 413, {"ok": False, "error": "样例超过 2 MB，请只截取前几十行/少量要素做体检。"}

    with tempfile.TemporaryDirectory(prefix="geodata-healthcheck-") as tmp:
        target = Path(tmp) / ("upload" + suffix)
        target.write_bytes(raw)
        try:
            inspection = inspect_source(target, sample_size=3)
            plan = plan_rules(target, sample_size=3)
        except Exception as exc:  # noqa: BLE001 - show a useful message to the visitor
            return 400, {"ok": False, "error": f"解析失败：{type(exc).__name__}: {exc}"}

    result = {
        "ok": True,
        "filename": name,
        "source_type": inspection.get("source_type"),
        "inspection": _trim_inspection(inspection),
        "plan": _trim_plan(plan),
    }
    return 200, result


class Handler(BaseHTTPRequestHandler):
    server_version = "GeoDatasSkillsHealthcheck/1.0"

    def log_message(self, fmt: str, *args) -> None:  # concise logs
        sys.stderr.write("[healthcheck] " + (fmt % args) + "\n")

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _bytes(self, data: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _safe_file(self, base: Path, relative: str) -> Path | None:
        try:
            candidate = (base / relative).resolve()
            candidate.relative_to(base.resolve())
        except (ValueError, OSError):
            return None
        return candidate if candidate.is_file() else None

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path in ("/", "/index.html"):
            target = CHECKUP_DIR / "index.html"
            if not target.is_file():
                self._bytes(b"checkup page missing", "text/plain; charset=utf-8", 404)
                return
            self._bytes(target.read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/api/health":
            self._json(200, {"ok": True, "service": "geodataskills-healthcheck"})
            return
        if path == "/api/sample":
            name = parse_qs(parsed.query).get("name", [""])[0]
            source = SAMPLES.get(name)
            if source is None or not source.is_file():
                self._json(404, {"ok": False, "error": "sample not found"})
                return
            self._bytes(source.read_bytes(), "text/plain; charset=utf-8")
            return
        if path.startswith("/assets/"):
            target = self._safe_file(ASSETS_DIR, path[len("/assets/"):])
            if target is None:
                self._json(404, {"ok": False, "error": "asset not found"})
                return
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._bytes(target.read_bytes(), content_type)
            return
        if path == "/favicon.ico":
            self._bytes(b"", "image/x-icon", 204)
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/api/healthcheck":
            self._json(404, {"ok": False, "error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._json(400, {"ok": False, "error": "no file content"})
            return
        if length > MAX_UPLOAD_BYTES:
            self._json(413, {"ok": False, "error": "样例超过 2 MB，请截取少量行或要素。"})
            return
        raw = self.rfile.read(length)
        filename = parse_qs(parsed.query).get("filename", ["sample.csv"])[0]
        status, payload = healthcheck_bytes(filename, raw)
        self._json(status, payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the local GeoDatasSkills healthcheck entry.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"GeoDatasSkills 免费体检入口: http://{args.host}:{args.port}/")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
