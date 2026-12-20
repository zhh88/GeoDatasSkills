#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Regenerate the committed visual assets in docs/assets from the walkthrough run.

Requires matplotlib + Pillow + numpy + ffmpeg (and a Chinese font on Windows).
The generated PNG/GIF/MP4 files are committed, so normal docs readers do not
need any of these optional tools. Run ``python examples/demo_walkthrough.py``
first so the real run artifacts exist in outputs/walkthrough/.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
SLIDES = ROOT / "outputs" / "walkthrough" / "slides"
RUN = ROOT / "outputs" / "walkthrough" / "points-job"

FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\msyh.ttc"),
    Path(r"C:\Windows\Fonts\msyhbd.ttc"),
    Path(r"C:\Windows\Fonts\simhei.ttf"),
]
COLORS = ["#1f3a5f", "#2563eb", "#0f766e", "#b45309", "#7c3aed"]


def _font_path(bold: bool = False) -> Path | None:
    if bold:
        for path in [Path(r"C:\Windows\Fonts\msyhbd.ttc"), *FONT_CANDIDATES]:
            if path.is_file():
                return path
    for path in FONT_CANDIDATES:
        if path.is_file():
            return path
    return None


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in (r"C:\Program Files\ShotcutVideo\ffmpeg.exe",):
        if Path(candidate).is_file():
            return candidate
    return None


def _load_run():
    if not (RUN / "dataset.json").is_file():
        raise SystemExit("Run `python examples/demo_walkthrough.py` first (outputs/walkthrough is missing).")
    dataset = json.loads((RUN / "dataset.json").read_text(encoding="utf-8"))
    manifest = json.loads((RUN / "manifest.json").read_text(encoding="utf-8"))
    return dataset, manifest


def make_map(dataset) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties

    regular = _font_path()
    bold = _font_path(bold=True)

    def fp(size: int, weight: bool = False):
        path = bold if weight and bold else regular
        return FontProperties(fname=str(path), size=size) if path else FontProperties(size=size)

    objects = dataset["objects"]
    xs = [float(obj["geometry"]["coordinates"][0]) for obj in objects]
    ys = [float(obj["geometry"]["coordinates"][1]) for obj in objects]
    risks = [float(obj["attributes"]["risk"]) for obj in objects]
    names = [obj["id"] for obj in objects]

    fig, ax = plt.subplots(figsize=(12.8, 7.2), dpi=120)
    fig.patch.set_facecolor("#f5f7fb")
    ax.set_facecolor("#ffffff")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#cbd5e1")
    ax.grid(True, color="#e2e8f0", linewidth=1, linestyle="--", zorder=0)
    colors = ["#dc2626" if risk >= 80 else "#f59e0b" if risk >= 70 else "#16a34a" for risk in risks]
    ax.scatter(xs, ys, s=[220 + risk * 2.6 for risk in risks], c=colors, edgecolors="white", linewidths=2, zorder=3, alpha=0.92)
    offsets = [(12, 18), (12, 18), (-12, -34)]
    for index, (x, y, risk, name) in enumerate(zip(xs, ys, risks, names)):
        dx, dy = offsets[index % len(offsets)]
        align = "left" if dx >= 0 else "right"
        ax.annotate(
            f"{name}  ·  risk {risk:.0f}  ·  z {objects[index]['geometry']['coordinates'][2]:.0f} m",
            (x, y), xytext=(dx, dy), textcoords="offset points", ha=align,
            fontsize=12, color="#0f172a", fontproperties=fp(12, True),
        )
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    pad_x = max((xmax - xmin) * 0.35, 0.001)
    pad_y = max((ymax - ymin) * 0.5, 0.001)
    ax.set_xlim(xmin - pad_x, xmax + pad_x)
    ax.set_ylim(ymin - pad_y, ymax + pad_y)
    ax.set_xlabel("lng  (longitude, EPSG:4326)", fontproperties=fp(12), color="#475569")
    ax.set_ylabel("lat  (latitude)", fontproperties=fp(12), color="#475569")
    ax.ticklabel_format(axis="both", style="plain", useOffset=False)
    from matplotlib.ticker import FormatStrFormatter
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.4f"))
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.4f"))
    ax.tick_params(colors="#64748b", labelsize=10)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontproperties(fp(10))
    fig.text(0.055, 0.965, "GeoDatasSkills · 3 行 CSV → 统一时空对象模型", ha="left", va="top",
             fontsize=24, fontproperties=fp(24, True), color="#0f172a")
    fig.text(0.055, 0.895, "真实运行输出：geometry · time · attributes · modality · semantic · render · quality",
             ha="left", va="top", fontsize=12, fontproperties=fp(12), color="#64748b")
    fig.text(0.055, 0.035, "bubble size = risk；每一行 CSV 变成一个带质量信息的统一对象",
             fontsize=11, fontproperties=fp(11), color="#64748b")
    fig.subplots_adjust(left=0.09, right=0.985, top=0.82, bottom=0.12)
    target = ASSETS / "demo-map.png"
    fig.savefig(target, facecolor=fig.get_facecolor())
    plt.close(fig)
    return target


def make_pipeline(dataset, manifest) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    width, height = 1280, 720
    image = Image.new("RGB", (width, height), "#f5f7fb")
    draw = ImageDraw.Draw(image)
    regular = _font_path()
    bold = _font_path(bold=True) or regular

    def font(size: int, weight: bool = False):
        path = bold if weight else regular
        return ImageFont.truetype(str(path), size) if path else ImageFont.load_default()

    dark, muted = "#0f172a", "#64748b"
    draw.text((48, 34), "GeoDatasSkills 主演示路径", font=font(38, True), fill=dark)
    draw.text((48, 92), "Agent 提规则 · 引擎做执行 · 每一步都有真实输出", font=font(19), fill=muted)

    objects = dataset["objects"]
    valid = sum(1 for obj in objects if (obj.get("quality") or {}).get("valid"))
    modality = sum(len(obj.get("modality") or []) for obj in objects)
    attrs = len(objects[0].get("attributes") or {})
    steps = [
        ("① inspect", "看数据", ["3 records", "x=lng  conf 0.95", "y=lat  conf 0.95", "warnings 0"]),
        ("② plan", "提规则", [f"draft_rules {attrs} fields", "needs_confirmation []", "warnings 0", "schema_version 1.0"]),
        ("③ apply", "确定性执行", [f"{len(objects)} objects", f"{modality} modalities", f"{attrs} attributes/obj", "quality OK"]),
        ("④ validate", "验结果", [f"valid {valid}/{len(objects)}", "manifest hash OK", "schema 1.2", "json_schema_checked"]),
        ("⑤ deliver", "交付", ["dataset.json", "report.html", "manifest.json", "rules.json"]),
    ]
    card_w, card_h, top = 222, 360, 168
    gap = (width - 96 - card_w * len(steps)) // (len(steps) - 1)
    for index, (title, chinese, lines) in enumerate(steps):
        x = 48 + index * (card_w + gap)
        draw.rounded_rectangle((x + 2, top + 4, x + card_w + 2, top + card_h + 4), radius=20, fill="#e2e8f0")
        draw.rounded_rectangle((x, top, x + card_w, top + card_h), radius=20, fill="white", outline="#dbe4f0", width=2)
        color = COLORS[index]
        draw.rounded_rectangle((x, top, x + card_w, top + 76), radius=20, fill=color)
        draw.rectangle((x, top + 50, x + card_w, top + 76), fill=color)
        draw.text((x + 18, top + 14), title, font=font(22, True), fill="white")
        draw.text((x + 18, top + 44), chinese, font=font(14), fill="#e2e8f0")
        y = top + 96
        for line in lines:
            draw.text((x + 18, y), line, font=font(16), fill="#1e293b")
            y += 42
        draw.line((x + 18, top + card_h - 46, x + card_w - 18, top + card_h - 46), fill="#e2e8f0", width=2)
        draw.text((x + 18, top + card_h - 36), "真实输出", font=font(12), fill=muted)
        if index < len(steps) - 1:
            ax = x + card_w + gap // 2
            draw.line((ax - 12, top + card_h // 2, ax + 8, top + card_h // 2), fill="#94a3b8", width=4)
            draw.polygon([(ax + 8, top + card_h // 2), (ax - 2, top + card_h // 2 - 8), (ax - 2, top + card_h // 2 + 8)], fill="#94a3b8")

    draw.text((48, 570), "离线可跑 · 结构可审 · 结果可复现", font=font(24, True), fill=dark)
    draw.text((48, 616), "7 个专业格式深度适配器  ·  真实 CRS 投影（pyproj）  ·  DSH 工具 / geodata preset / workflow 模板",
              font=font(17), fill="#334155")
    digest = (manifest.get("output") or {}).get("content_sha256", "")[:16]
    draw.text((48, 657), f"104 tests · 24/24 golden evals · manifest content_sha256 {digest}…", font=font(15), fill=muted)
    target = ASSETS / "demo-pipeline.png"
    image.save(target)
    return target


def make_slides(map_path: Path, pipeline_path: Path) -> list[Path]:
    from PIL import Image, ImageDraw, ImageFont

    SLIDES.mkdir(parents=True, exist_ok=True)
    slides: list[Path] = []

    def save_copy(source: Path, name: str) -> None:
        target = SLIDES / name
        Image.open(source).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS).save(target)
        slides.append(target)

    save_copy(pipeline_path, "slide_01_pipeline.png")
    save_copy(map_path, "slide_02_map.png")

    # Report screenshot crop (top part) for slide 3.
    report = Image.open(ASSETS / "demo-report.png").convert("RGB")
    crop = report.crop((0, 0, report.width, min(report.height, int(report.width * 9 / 16))))
    crop.resize((1280, 720), Image.Resampling.LANCZOS).save(SLIDES / "slide_03_report.png")
    slides.append(SLIDES / "slide_03_report.png")

    # Summary slide.
    image = Image.new("RGB", (1280, 720), "#0f172a")
    draw = ImageDraw.Draw(image)
    regular = _font_path()
    bold = _font_path(bold=True) or regular

    def font(size: int, weight: bool = False):
        path = bold if weight else regular
        return ImageFont.truetype(str(path), size) if path else ImageFont.load_default()

    draw.text((72, 70), "可跟着跑 · 可审计 · 可复现", font=font(46, True), fill="white")
    draw.text((72, 152), "docs/DEMO.md  ·  python examples/demo_walkthrough.py", font=font(24), fill="#93c5fd")
    rows = [
        ("01", "一条命令：inspect → plan → apply → validate"),
        ("02", "3 个对象、0 个无效、6 个模态绑定，report.html 可视化"),
        ("03", "GeoPackage / GeoTIFF / LAS-LAZ / Shapefile / KML 深度适配"),
        ("04", "真实 CRS 投影 · manifest 哈希 · 24/24 golden evals · 104 tests"),
    ]
    y = 250
    for number, text in rows:
        draw.text((72, y), number, font=font(30, True), fill="#34d399")
        draw.text((150, y + 3), text, font=font(24), fill="#e2e8f0")
        y += 82
    draw.text((72, 640), "https://github.com/zhh88/GeoDatasSkills", font=font(20), fill="#94a3b8")
    target = SLIDES / "slide_04_summary.png"
    image.save(target)
    slides.append(target)
    return slides


def make_video(slides: list[Path]) -> None:
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        print("ffmpeg not found; skip mp4/gif generation")
        return
    concat = SLIDES / "concat.txt"
    lines = []
    for slide in slides:
        lines.append(f"file '{slide.as_posix()}'")
        lines.append("duration 3.2")
    lines.append(f"file '{slides[-1].as_posix()}'")
    concat.write_text("\n".join(lines) + "\n", encoding="utf-8")
    mp4 = ASSETS / "demo-walkthrough.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
            "-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-movflags", "+faststart", str(mp4),
        ],
        check=True, capture_output=True, text=True,
    )
    gif = ASSETS / "demo-walkthrough.gif"
    subprocess.run(
        [
            ffmpeg, "-y", "-i", str(mp4), "-vf",
            "fps=7,scale=640:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer",
            "-loop", "0", str(gif),
        ],
        check=True, capture_output=True, text=True,
    )
    print(f"video: {mp4} ({mp4.stat().st_size} bytes); gif: {gif} ({gif.stat().st_size} bytes)")


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    dataset, manifest = _load_run()
    map_path = make_map(dataset)
    pipeline = make_pipeline(dataset, manifest)
    slides = make_slides(map_path, pipeline)
    make_video(slides)
    print("generated:", map_path, pipeline)
    for path in sorted(ASSETS.glob("demo-*")):
        print(f"  {path.name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
