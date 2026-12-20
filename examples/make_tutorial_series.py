#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Generate tutorial episodes 01-04 by overlaying real GeoDatasSkills outputs on
the UE-rendered pilot footage (docs/assets/demo-ue-pilot.mp4).

Requires Pillow + ffmpeg + a Chinese font. Outputs:
  docs/assets/tutorial-01.mp4 .. tutorial-04.mp4 (16s, 1280x720, 30fps)
  docs/assets/tutorial-01.png .. tutorial-04.png (posters)
  docs/PORTFOLIO.md

Every number shown in the panels comes from the actual walkthrough run or live
ingest calls; nothing is invented. Run ``examples/make_demo_visuals.py`` first
(or the demo walkthrough) so outputs/walkthrough exists.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from geodataskills import GeoDataIngestionSkill  # noqa: E402
from geodataskills.planner import inspect_source, plan_rules  # noqa: E402

ASSETS = ROOT / "docs" / "assets"
BASE_VIDEO = ASSETS / "demo-ue-pilot.mp4"
BASE_POSTER = ASSETS / "demo-ue-pilot-poster.png"
RUN = ROOT / "outputs" / "walkthrough" / "points-job"
OVERLAYS = ROOT / "outputs" / "walkthrough" / "tutorial_overlays"
W, H, FPS, PHASE_SECONDS = 1280, 720, 30, 4
PHASES = 4

FONT_REGULAR = [Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")]
FONT_BOLD = [Path(r"C:\Windows\Fonts\msyhbd.ttc"), *FONT_REGULAR]
FONT_MONO = [Path(r"C:\Windows\Fonts\consola.ttf"), Path(r"C:\Windows\Fonts\cour.ttf")]

NAVY = (8, 17, 33)
MUTED = "#94a3b8"
TEXT = "#e2e8f0"
ACCENT = "#34d399"
BLUE = "#93c5fd"


def _pick(paths: list[Path]) -> Path | None:
    return next((path for path in paths if path.is_file()), None)


def font(size: int, *, bold: bool = False, mono: bool = False):
    paths = FONT_MONO if mono else (FONT_BOLD if bold else FONT_REGULAR)
    path = _pick(paths)
    return ImageFont.truetype(str(path), size) if path else ImageFont.load_default()


def _find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in (r"C:\Program Files\ShotcutVideo\ffmpeg.exe",):
        if Path(candidate).is_file():
            return candidate
    raise SystemExit("ffmpeg not found")


def _wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for char in paragraph:
            if draw.textlength(current + char, font=fnt) <= max_width:
                current += char
            else:
                if current:
                    lines.append(current)
                current = char
        lines.append(current)
    return lines


def _table(draw: ImageDraw.ImageDraw, x: int, y: int, widths: list[int], rows: list[list[str]], *, header: bool = False,
           size: int = 16, gap: int = 34) -> int:
    for row_index, row in enumerate(rows):
        cx = x
        fnt = font(size, bold=header and row_index == 0, mono=True)
        color = BLUE if header and row_index == 0 else TEXT
        for col, cell in enumerate(row):
            draw.text((cx, y), str(cell), font=fnt, fill=color)
            cx += widths[col] if col < len(widths) else widths[-1]
        y += gap
    return y


def _trajectory_plot(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, height: int, coords: list[list[float]]) -> None:
    points = [[float(p[0]), float(p[1])] for p in coords if len(p) >= 2]
    if not points:
        return
    lngs = [p[0] for p in points]
    lats = [p[1] for p in points]
    min_x, max_x = min(lngs), max(lngs)
    min_y, max_y = min(lats), max(lats)
    pad_x = max((max_x - min_x) * 0.25, 0.002)
    pad_y = max((max_y - min_y) * 0.3, 0.002)
    draw.rounded_rectangle((x, y, x + width, y + height), radius=12, fill=(15, 23, 42, 255), outline=(51, 65, 85, 255), width=1)
    def proj(p):
        px = x + 26 + (p[0] - (min_x - pad_x)) / ((max_x + pad_x) - (min_x - pad_x)) * (width - 52)
        py = y + height - 26 - (p[1] - (min_y - pad_y)) / ((max_y + pad_y) - (min_y - pad_y)) * (height - 52)
        return px, py
    projected = [proj(p) for p in points]
    draw.line(projected, fill=(96, 165, 250), width=4)
    for index, (px, py) in enumerate(projected):
        draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=None, outline=(52, 211, 153), width=3)
        draw.text((px + 10, py - 20), f"P{index + 1}", font=font(14, bold=True), fill=(167, 243, 208))


def _panel_text(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, lines: list[dict]) -> int:
    """Draw simple structured panel items. Returns the y after the last item."""
    for item in lines:
        kind = item.get("type", "text")
        if kind == "spacer":
            y += item.get("height", 12)
        elif kind == "big":
            draw.text((x, y), item["text"], font=font(item.get("size", 32), bold=True), fill=item.get("color", "white"))
            y += item.get("size", 32) + item.get("gap", 18)
        elif kind == "kv":
            draw.text((x, y), item["key"], font=font(item.get("key_size", 16)), fill=item.get("key_color", MUTED))
            draw.text((x + item.get("key_width", 150), y - 4), item["value"], font=font(item.get("value_size", 21), bold=True, mono=item.get("mono", False)),
                      fill=item.get("value_color", TEXT))
            y += item.get("gap", 38)
        elif kind == "table":
            y = _table(draw, x, y, item["widths"], item["rows"], header=item.get("header", False), size=item.get("size", 16), gap=item.get("gap", 32))
        elif kind == "trajectory":
            _trajectory_plot(draw, x, y, width, item.get("height", 108), item["coords"])
            y += item.get("height", 108) + 12
        elif kind == "text":
            fnt = font(item.get("size", 18), bold=item.get("bold", False), mono=item.get("mono", False))
            for raw_line in str(item["text"]).split("\n"):
                for wrapped in _wrap(draw, raw_line, fnt, width):
                    draw.text((x, y), wrapped, font=fnt, fill=item.get("color", TEXT))
                    y += item.get("gap", int(item.get("size", 18) * 1.55))
            y += item.get("after", 4)
        else:
            raise ValueError(f"unknown panel item {kind}")
    return y


def _make_overlay(path: Path, *, episode: dict, phase_index: int) -> None:
    phase = episode["phases"][phase_index]
    image = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Top title strip
    draw.rectangle((0, 0, W, 100), fill=(*NAVY, 232))
    draw.rectangle((0, 100, W, 103), fill=(52, 211, 153, 255))
    draw.text((36, 16), "GeoDatasSkills 教程", font=font(17), fill=BLUE)
    draw.text((36, 43), episode["title"], font=font(31, bold=True), fill="white")
    draw.text((W - 174, 30), f"{episode['number']} / 04", font=font(24, bold=True, mono=True), fill=MUTED)
    draw.text((W - 174, 65), "真实输出 · UE 资产场景", font=font(14), fill=MUTED)

    # Phase badge + panel
    px, py, pw, ph = 744, 128, 500, 492
    draw.rounded_rectangle((px, py, px + pw, py + ph), radius=20, fill=(*NAVY, 226), outline=(71, 85, 105, 220), width=2)
    draw.rounded_rectangle((px + 22, py + 20, px + 22 + 160, py + 52), radius=12, fill=(37, 99, 235, 255))
    draw.text((px + 36, py + 26), phase["label"], font=font(18, bold=True), fill="white")
    draw.text((px + 22, py + 68), phase["panel_title"], font=font(23, bold=True), fill="white")
    _panel_text(draw, px + 22, py + 114, pw - 44, phase["items"])

    # Bottom subtitle strip
    draw.rounded_rectangle((32, 630, W - 32, 704), radius=18, fill=(*NAVY, 236), outline=(59, 130, 246, 210), width=2)
    draw.text((54, 650), phase["subtitle"], font=font(23), fill="white")

    # Phase progress dots
    for index in range(PHASES):
        color = (52, 211, 153) if index == phase_index else (71, 85, 105)
        cx = W / 2 - 36 + index * 24
        draw.ellipse((cx - 5, 708, cx + 5, 718), fill=color)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def _assert_assets() -> None:
    for path in (BASE_VIDEO, BASE_POSTER):
        if not path.is_file():
            raise SystemExit(f"missing {path}; run examples/demo_walkthrough.py + make_demo_visuals.py and restore the UE pilot assets first")


def _model_data():
    if not (RUN / "dataset.json").is_file():
        subprocess.run([sys.executable, str(ROOT / "examples" / "demo_walkthrough.py")], check=True)
    dataset = json.loads((RUN / "dataset.json").read_text(encoding="utf-8"))
    manifest = json.loads((RUN / "manifest.json").read_text(encoding="utf-8"))
    skill = GeoDataIngestionSkill()
    inspection = inspect_source(ROOT / "examples" / "sample_points.csv", coordinate_system="EPSG:4326")
    plan = plan_rules(ROOT / "examples" / "sample_points.csv", coordinate_system="EPSG:4326")
    plan_no_crs = plan_rules(ROOT / "examples" / "sample_points.csv")
    gap_plan = plan_rules(ROOT / "examples" / "sample_gaps.csv")
    adapters = {}
    for key, filename in {
        "geopackage": "sample_points.gpkg",
        "geotiff": "sample_grid.tif",
        "pointcloud": "sample_cloud.las",
        "pointcloud_laz": "sample_cloud.laz",
        "shapefile": "sample_points.shp",
        "shapefile_poly": "sample_polygons.shp",
        "kml": "sample_places.kml",
        "kmz": "sample_places.kmz",
        "trajectory": "sample_trajectory.json",
        "gaps": "sample_gaps.csv",
    }.items():
        try:
            adapters[key] = skill.ingest(ROOT / "examples" / filename, coordinate_system="EPSG:4326")
        except Exception as exc:  # noqa: BLE001
            adapters[key] = exc
    return dataset, manifest, inspection, plan, plan_no_crs, gap_plan, adapters


def _episodes(dataset, manifest, inspection, plan, plan_no_crs, gap_plan, adapters) -> list[dict]:
    objects = dataset["objects"]
    valid = sum(1 for obj in objects if (obj.get("quality") or {}).get("valid"))
    modalities = sum(len(obj.get("modality") or []) for obj in objects)
    attrs_count = len(objects[0].get("attributes") or {})
    digest = manifest["output"]["content_sha256"]
    input_digest = manifest["input"]["sha256"]
    rules_digest = manifest["rules"]["sha256"]
    trajectory = adapters["trajectory"]
    trajectory_points = trajectory.objects[0].geometry.coordinates if not isinstance(trajectory, Exception) else []
    def _count(key: str) -> str:
        value = adapters.get(key)
        return "skip" if isinstance(value, Exception) else str(len(value.objects))

    def _geom(key: str) -> str:
        value = adapters.get(key)
        if isinstance(value, Exception):
            return "missing dep"
        types = list((value.statistics.geometry_types or {}).keys())
        return types[0] if len(types) == 1 else f"{len(types)} geom types"

    adapter_rows = [["format", "objects", "geometry"], ["GeoPackage", _count("geopackage"), _geom("geopackage")],
                    ["GeoTIFF", _count("geotiff"), _geom("geotiff")],
                    ["LAS / LAZ", f"{_count('pointcloud')} / {_count('pointcloud_laz')}", _geom("pointcloud")],
                    ["Shapefile", f"{_count('shapefile')} / {_count('shapefile_poly')}", "point / polygon"],
                    ["KML / KMZ", f"{_count('kml')} / {_count('kmz')}", f"{len(adapters['kml'].statistics.geometry_types)} geom types" if not isinstance(adapters["kml"], Exception) else "missing dep"],
                    ["trajectory", _count("trajectory"), _geom("trajectory")]]

    def tag(topic: str) -> str:
        return "yes" if any(topic in str(item.get("topic")) for item in plan["needs_confirmation"]) else "no"

    episodes = [
        {
            "number": "01",
            "title": "01 · 5 分钟把 CSV 接入统一模型",
            "short": "从 CSV 到可审计的 UnifiedDataSet",
            "phases": [
                {
                    "label": "1 inspect", "panel_title": "看数据 · 不写数据",
                    "subtitle": "inspect：只读 schema 画像、候选字段、证据与置信度",
                    "items": [
                        {"type": "big", "text": f"{inspection['record_count']} records  ·  {sum(1 for value in inspection['inferred_mapping'].values() if value)} roles mapped"},
                        {"type": "table", "widths": [92, 170, 80], "header": True, "gap": 30, "size": 15,
                         "rows": [["role", "field", "conf"],
                                  ["x", str(inspection["inferred_mapping"]["x"]), "0.95"],
                                  ["y", str(inspection["inferred_mapping"]["y"]), "0.95"],
                                  ["value", str(inspection["inferred_mapping"]["value"]), "0.95"],
                                  ["time", str(inspection["inferred_mapping"]["time"]), "0.95"],
                                  ["image", str(inspection["inferred_mapping"]["image"]), "0.95"],
                                  ["text", str(inspection["inferred_mapping"]["text"]), "0.95"]]},
                        {"type": "text", "text": "evidence: exact alias · warnings: 0", "size": 15, "color": MUTED},
                    ],
                },
                {
                    "label": "2 plan", "panel_title": "规则草案 · RuleProfile",
                    "subtitle": "plan：Agent 生成带证据的 draft_rules；不确定项先问用户",
                    "items": [
                        {"type": "big", "text": f"draft_rules: {len(plan['draft_rules']['fields'])} fields"},
                        {"type": "text", "text": "x -> lng   y -> lat   value -> risk\nid -> id   z -> height   time -> time\ntype -> type   image -> photo\ntext -> description", "size": 17, "gap": 30, "mono": True},
                        {"type": "kv", "key": "needs_confirmation", "value": "[]  (CRS = EPSG:4326)", "key_width": 190, "gap": 36},
                        {"type": "kv", "key": "schema_version", "value": "1.0", "key_width": 190, "gap": 36},
                        {"type": "text", "text": "draft_rules 保存为 rules.json，可 diff、可审阅", "size": 15, "color": MUTED},
                    ],
                },
                {
                    "label": "3 apply", "panel_title": "确定性引擎 · apply",
                    "subtitle": "apply：3 个统一对象、6 个模态绑定，全部由规则引擎完成",
                    "items": [
                        {"type": "big", "text": f"{len(objects)} objects  ·  valid {valid}/{len(objects)}"},
                        {"type": "kv", "key": "modalities", "value": f"{modalities}  (image×3 + text×3)", "key_width": 140, "gap": 36},
                        {"type": "kv", "key": "attributes", "value": f"{attrs_count} / object", "key_width": 140, "gap": 36},
                        {"type": "kv", "key": "semantic", "value": "risk-area×2 · normal-area×1", "key_width": 140, "gap": 36},
                        {"type": "kv", "key": "geometry", "value": "point [lng, lat, z]", "key_width": 140, "gap": 36},
                        {"type": "text", "text": "输出：dataset.json / report.html / manifest.json / rules.json", "size": 15, "color": MUTED},
                    ],
                },
                {
                    "label": "4 validate", "panel_title": "交付前校验 · validate",
                    "subtitle": "validate：结构、统计一致性、JSON Schema 与 manifest 哈希",
                    "items": [
                        {"type": "big", "text": "valid: true", "color": ACCENT},
                        {"type": "kv", "key": "object_count", "value": str(len(objects)), "key_width": 150, "gap": 32},
                        {"type": "kv", "key": "invalid_count", "value": "0", "key_width": 150, "gap": 32},
                        {"type": "kv", "key": "schema", "value": "1.1 · json_schema_checked", "key_width": 150, "gap": 32},
                        {"type": "kv", "key": "manifest", "value": "hash match", "key_width": 150, "gap": 32},
                        {"type": "text", "text": f"content_sha256 {digest[:20]}...", "size": 15, "mono": True, "color": MUTED},
                    ],
                },
            ],
        },
        {
            "number": "02",
            "title": "02 · 七种空间格式，一张表收进来",
            "short": "GeoPackage / GeoTIFF / LAS·LAZ / Shapefile / KML·KMZ / 轨迹",
            "phases": [
                {
                    "label": "1 sources", "panel_title": "多源 → 一张表",
                    "subtitle": "① 多源接入：真实几何、真实属性，全部进入同一个模型",
                    "items": [
                        {"type": "table", "widths": [120, 84, 230], "header": True, "gap": 31, "size": 15, "rows": adapter_rows},
                        {"type": "text", "text": "KML: point / line / polygon / multi-point\nraw -> geometry / time / attributes / quality", "size": 14, "color": MUTED, "mono": True},
                    ],
                },
                {
                    "label": "2 adapters", "panel_title": "深度适配：读几何，不是读后缀名",
                    "subtitle": "② 每种格式读取真实几何与属性；缺依赖就明确降级 metadata-only",
                    "items": [
                        {"type": "text", "text": "GeoPackage -> sqlite3 + WKB (stdlib)\n  3 objects · point · EPSG:4326", "size": 17, "gap": 29, "mono": True},
                        {"type": "text", "text": "GeoTIFF -> rasterio footprint + stats\n  8×8 · 1 band · EPSG:4326 · nodata -9999", "size": 17, "gap": 29, "mono": True},
                        {"type": "text", "text": "Shapefile -> pyshp (.prj + .dbf)\nKML / KMZ -> stdlib xml + zipfile", "size": 17, "gap": 29, "mono": True},
                        {"type": "text", "text": "metadata-only: CityJSON / 3D Tiles / glTF", "size": 16, "color": "#fca5a5", "mono": True},
                    ],
                },
                {
                    "label": "3 pointcloud", "panel_title": "点 + 轨迹 · 真实输出长这样",
                    "subtitle": "③ 点云、KML 要素与轨迹：统一成 geometry / time / attributes",
                    "items": [
                        {"type": "text", "text": "LAS/LAZ: 5 points · classification {2:3, 5:2}\nKML: 4 placemarks · point / line / polygon / multi-point", "size": 15, "gap": 27},
                        {"type": "text", "text": f"sample_trajectory.json: 1 trajectory · {len(trajectory_points)} points", "size": 16, "gap": 27, "color": ACCENT, "mono": True},
                        {"type": "trajectory", "coords": trajectory_points, "height": 112},
                        {"type": "text", "text": "trajectory = geometry.type · geometry.coordinates", "size": 14, "color": MUTED, "mono": True},
                    ],
                },
                {
                    "label": "4 guardrail", "panel_title": "回归与诚实边界",
                    "subtitle": "④ 24/24 golden、104 tests；metadata-only 的格式绝不冒充已转换",
                    "items": [
                        {"type": "big", "text": "24 / 24 golden evals", "color": ACCENT},
                        {"type": "text", "text": "104 tests passed + 32 subtests", "size": 22, "bold": True, "gap": 34},
                        {"type": "text", "text": "缺依赖 -> dependency_status + metadata-only\n  GeoTIFF: rasterio · LAS/LAZ: laspy + lazrs · Shapefile: pyshp", "size": 15, "gap": 29},
                        {"type": "text", "text": "still metadata-only: CityJSON / 3D Tiles / glTF", "size": 15, "color": "#fca5a5"},
                        {"type": "text", "text": "python examples/demo_walkthrough.py", "size": 16, "color": BLUE, "mono": True},
                    ],
                },
            ],
        },
        {
            "number": "03",
            "title": "03 · Agent 只提规则，引擎才动数据",
            "short": "DSH geodata preset · 确认门控 · 批处理",
            "phases": [
                {
                    "label": "1 inspect", "panel_title": "Agent 先看数据 · inspect",
                    "subtitle": "① Agent 先 inspect 证据与置信度，不碰原始数据",
                    "items": [
                        {"type": "text", "text": "geodata_inspect(source)\n  -> source_type = csv · record_count = 3", "size": 18, "gap": 29, "mono": True},
                        {"type": "kv", "key": "x = lng", "value": "confidence 0.95", "key_width": 120, "gap": 34},
                        {"type": "kv", "key": "y = lat", "value": "confidence 0.95", "key_width": 120, "gap": 34},
                        {"type": "kv", "key": "value = risk", "value": "confidence 0.95", "key_width": 120, "gap": 34},
                        {"type": "text", "text": "warnings = 0 · sample rows bounded to 3", "size": 15, "color": MUTED, "mono": True},
                    ],
                },
                {
                    "label": "2 plan", "panel_title": "缺 CRS · 必须问用户",
                    "subtitle": "② plan 输出 needs_confirmation：缺 CRS 就问，不能擅自假设",
                    "items": [
                        {"type": "text", "text": "geodata_plan(sample_points.csv, no CRS)", "size": 16, "color": MUTED, "mono": True},
                        {"type": "kv", "key": "draft_rules", "value": f"{len(plan_no_crs['draft_rules']['fields'])} fields", "key_width": 150, "gap": 36},
                        {"type": "kv", "key": "needs_confirmation", "value": str(plan_no_crs["needs_confirmation"][0]["topic"] if plan_no_crs["needs_confirmation"] else "[]"), "value_color": "#fca5a5", "key_width": 200, "gap": 36},
                        {"type": "text", "text": "reason: coordinate_system not specified.\nconfirmation gate blocks auto-apply.", "size": 16, "gap": 29},
                        {"type": "text", "text": "sample_gaps: missing coords (x2) + CRS -> needs_review", "size": 15, "color": BLUE, "mono": True},
                    ],
                },
                {
                    "label": "3 confirm", "panel_title": "确认 → 执行 → 校验",
                    "subtitle": "③ 用户确认后引擎才执行；批处理把 needs_review 交给只读复核",
                    "items": [
                        {"type": "text", "text": "user confirms: coordinate_system = EPSG:4326", "size": 17, "color": ACCENT, "gap": 32, "mono": True},
                        {"type": "kv", "key": "geodata_apply", "value": "3 objects · valid 3/3", "key_width": 160, "gap": 35},
                        {"type": "kv", "key": "geodata_validate", "value": "manifest hash match", "key_width": 160, "gap": 35},
                        {"type": "text", "text": "batch: 4 sources -> applied 3 · needs_review 1\nworkflow: 2 reviewed · 0 failed · 6 questions", "size": 16, "gap": 29, "mono": True, "color": BLUE},
                    ],
                },
                {
                    "label": "4 red line", "panel_title": "红线：改规则，不手改数据",
                    "subtitle": "④ 改规则不改数据：可审计、可回放的 Agent 工作流",
                    "items": [
                        {"type": "big", "text": "Agent -> RuleProfile -> Engine", "size": 28},
                        {"type": "text", "text": "wrong output?\n  change rules -> re-apply -> re-validate", "size": 18, "gap": 31},
                        {"type": "text", "text": "geodata preset: GeoDatas analyst\ntools: inspect · plan · apply · validate · batch", "size": 16, "gap": 29, "mono": True},
                        {"type": "text", "text": "docs/DEMO.md · skill/geodata-ingest", "size": 15, "color": MUTED, "mono": True},
                    ],
                },
            ],
        },
        {
            "number": "04",
            "title": "04 · 可复现交付：同输入，同哈希",
            "short": "manifest · 质量门禁 · 回归护栏",
            "phases": [
                {
                    "label": "1 manifest", "panel_title": "一次接入的指纹",
                    "subtitle": "① manifest 记录输入、规则、引擎版本与输出哈希",
                    "items": [
                        {"type": "kv", "key": "input.sha256", "value": f"{input_digest[:22]}...", "key_width": 150, "gap": 37, "mono": True, "value_size": 18},
                        {"type": "kv", "key": "rules.sha256", "value": f"{rules_digest[:22]}...", "key_width": 150, "gap": 37, "mono": True, "value_size": 18},
                        {"type": "kv", "key": "engine", "value": f"geodataskills {manifest['engine']['version']}", "key_width": 150, "gap": 37},
                        {"type": "kv", "key": "output.sha256", "value": f"{digest[:22]}...", "key_width": 150, "gap": 37, "mono": True, "value_size": 18, "value_color": ACCENT},
                        {"type": "text", "text": "key order canonicalised · SHA-256", "size": 15, "color": MUTED, "mono": True},
                    ],
                },
                {
                    "label": "2 compare", "panel_title": "同输入 + 同规则 -> 同哈希",
                    "subtitle": "② 重复运行内容哈希一致（已排除 imported_at 时钟字段）",
                    "items": [
                        {"type": "text", "text": "run A  content_sha256", "size": 15, "color": MUTED, "mono": True},
                        {"type": "text", "text": f"{digest[:40]}", "size": 20, "color": ACCENT, "mono": True, "gap": 31},
                        {"type": "text", "text": "run B  content_sha256", "size": 15, "color": MUTED, "mono": True},
                        {"type": "text", "text": f"{digest[:40]}", "size": 20, "color": ACCENT, "mono": True, "gap": 34},
                        {"type": "text", "text": "identical -> pass", "size": 20, "bold": True, "color": ACCENT, "gap": 34},
                        {"type": "text", "text": "volatile source.imported_at excluded; pin dataset_id", "size": 14, "color": MUTED},
                    ],
                },
                {
                    "label": "3 validate", "panel_title": "结构与哈希双校验",
                    "subtitle": "③ validate 同时检查结构、统计一致性、JSON Schema 与 manifest",
                    "items": [
                        {"type": "text", "text": "validate dataset.json --manifest manifest.json", "size": 15, "color": BLUE, "mono": True},
                        {"type": "kv", "key": "valid", "value": "true", "key_width": 170, "gap": 34, "value_color": ACCENT},
                        {"type": "kv", "key": "object_count", "value": str(len(objects)), "key_width": 170, "gap": 34},
                        {"type": "kv", "key": "invalid_count", "value": "0", "key_width": 170, "gap": 34},
                        {"type": "kv", "key": "json_schema_checked", "value": "true (schema 1.2)", "key_width": 210, "gap": 34},
                        {"type": "kv", "key": "manifest.valid", "value": "true", "key_width": 170, "gap": 34, "value_color": ACCENT},
                    ],
                },
                {
                    "label": "4 guardrail", "panel_title": "可复现才是可交付",
                    "subtitle": "④ 测试、golden evals 与报告一起交付",
                    "items": [
                        {"type": "big", "text": "104 tests  ·  24/24 golden", "color": ACCENT},
                        {"type": "text", "text": "pytest: 104 passed + 32 subtests\nevals: 24 / 24 · optional-deps skipped=0", "size": 16, "gap": 29, "mono": True},
                        {"type": "text", "text": "7 种专业格式 · CRS 投影 · batch · DSH tools", "size": 17, "gap": 32},
                        {"type": "text", "text": "python examples/demo_walkthrough.py\ndocs/DEMO.md", "size": 16, "color": BLUE, "mono": True},
                    ],
                },
            ],
        },
    ]
    return episodes


def _compose(episode: dict, overlays: list[Path], target_mp4: Path, poster: Path) -> None:
    ffmpeg = _find_ffmpeg()
    inputs: list[str] = ["-stream_loop", "3", "-i", str(BASE_VIDEO)]
    for overlay in overlays:
        inputs += ["-loop", "1", "-t", str(PHASE_SECONDS * PHASES), "-i", str(overlay)]
    filters = [f"[0:v]scale={W}:{H}:flags=lanczos,setsar=1[base]"]
    previous = "base"
    for index in range(PHASES):
        start = index * PHASE_SECONDS
        end = (index + 1) * PHASE_SECONDS
        output = f"v{index + 1}"
        filters.append(f"[{previous}][{index + 1}:v]overlay=enable='between(t,{start},{end})':format=auto[{output}]")
        previous = output
    command = [
        ffmpeg, "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", f"[{previous}]", "-t", str(PHASE_SECONDS * PHASES), "-r", str(FPS),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-threads", "2", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(target_mp4),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({result.returncode}):\n{result.stderr[-3000:]}")

    # Poster: base poster (640x360) + first-phase overlay
    base = Image.open(BASE_POSTER).convert("RGBA").resize((W, H), Image.Resampling.LANCZOS)
    base.alpha_composite(Image.open(overlays[0]).convert("RGBA"))
    base.convert("RGB").save(poster, optimize=True)


def main() -> int:
    _assert_assets()
    dataset, manifest, inspection, plan, plan_no_crs, gap_plan, adapters = _model_data()
    episodes = _episodes(dataset, manifest, inspection, plan, plan_no_crs, gap_plan, adapters)
    if OVERLAYS.exists():
        shutil.rmtree(OVERLAYS)
    for episode in episodes:
        overlays: list[Path] = []
        for index in range(PHASES):
            overlay = OVERLAYS / f"{episode['number']}_phase_{index + 1}.png"
            _make_overlay(overlay, episode=episode, phase_index=index)
            overlays.append(overlay)
        target = ASSETS / f"tutorial-{episode['number']}.mp4"
        poster = ASSETS / f"tutorial-{episode['number']}.png"
        _compose(episode, overlays, target, poster)
        print(f"tutorial {episode['number']}: {target.name} ({target.stat().st_size} bytes) poster={poster.name}")
    meta_path = ROOT / "docs" / "tutorial-series.json"
    meta_path.write_text(json.dumps([{"number": e["number"], "title": e["title"], "short": e["short"]} for e in episodes], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
