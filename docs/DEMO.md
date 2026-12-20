# GeoDatasSkills 示例操作手册（v0.12.0）

本手册给出可以在 5 分钟内跑通、又适合录屏或现场演示的操作路径。所有数据均为仓库内置的合成样例，不涉及客户数据。

## 视觉预览（真实运行输出）

![GeoDatasSkills 主演示路径：inspect → plan → apply → validate](assets/demo-pipeline.png)

![3 行 CSV → 统一时空对象模型：每个点带有风险与高程标注](assets/demo-map.png)

![由 outputs/walkthrough/points-job/report.html 真实截取的统一时空对象报告](assets/demo-report.png)

▶ [观看 13 秒演示视频（MP4）](assets/demo-walkthrough.mp4) · [GIF 预览](assets/demo-walkthrough.gif)

**教程系列 01–04（16 秒微教程，真实数据面板叠加 UE 真实资产场景）**：[作品集 PORTFOLIO.md](PORTFOLIO.md)

> 以上素材来自 `python examples/demo_walkthrough.py` 的真实运行输出（合成样例）。可用 `python examples/make_demo_visuals.py` 重新生成（依赖 matplotlib、Pillow、ffmpeg 与中文字体）；`demo-report.png` 由 headless 浏览器截取 `report.html` 得到。

### agentViewer 真实 UE 资产先导片（pilot）

![agentViewer 先导片：track + UE StarterContent 资产在 PIE 中真实渲染](assets/demo-ue-pilot-poster.png)

▶ [观看 4 秒 UE 实拍先导片（draft 640×360，MP4）](assets/demo-ue-pilot.mp4)

- 生成方式：agentViewer `track` 模板 + UE 5.4 项目中的 `StarterContent` 真实资产（`SM_Bush` / `SM_Rock` / `SM_Statue` / `Pillar_50x500`）。在真实 UE PIE 中用 `agentviewer_render` 同款执行管线渲染：120 帧 / 30fps / 4s，`assert_motion` 与 `assert_artifact` 均通过。
- 已发布为 agentViewer Work `work-20261220-175605-8afdef`（本地作品页：`http://127.0.0.1:8777/s/work-20261220-175605-8afdef`，需 agentViewer 服务运行）。
- 说明：这里使用的是**通用 3D 场景资产**做视觉包装；真实空间数据可视化仍以上面的 `demo-map.png` / `demo-report.png` 为准。agentViewer 的 `points`/`pointcloud` IR 目前为预留，尚未实现真正的点云渲染。

## 0. 环境准备

```bash
python -m pip install -e ".[formats]"     # 或 pip install -e ".[dev]" 跑测试
python -m pytest -q                        # 110 passed + 32 subtests
python evals/run_evals.py                  # 24/24 golden cases
```

如果 `geodataskills` 命令不在 PATH，用 `python -m geodataskills` 代替。

一键演示（同一套流程的 Python 版）：

```bash
python examples/demo_walkthrough.py
```

它会把产物写到 `outputs/walkthrough/`：inspect → plan → apply → validate → CRS 投影 → 5 类深度适配器 → 批量预检/应用。

---

## 1. 五分钟主演示：从 CSV 到可审计的统一时空对象

```bash
# ① 看数据：返回记录数、字段候选映射（带证据与置信度）、样例行、警告
python -m geodataskills inspect examples/sample_points.csv --coordinate-system EPSG:4326 --pretty

# ② 生成规则草案（输出 JSON 里 draft_rules 可直接保存为 rules.json）
python -m geodataskills plan examples/sample_points.csv --coordinate-system EPSG:4326 > outputs/plan.json

# ③ 把 plan.json 里的 draft_rules 保存成 outputs/rules.json 后执行
python -m geodataskills apply examples/sample_points.csv \
  --rules outputs/rules.json --out-dir outputs/demo --dataset-id demo --pretty

# ④ 校验 dataset 结构与 manifest 哈希
python -m geodataskills validate outputs/demo/dataset.json \
  --manifest outputs/demo/manifest.json --pretty
```

`apply` 产物（演示时重点展示）：

| 产物 | 展示点 |
|---|---|
| `outputs/demo/dataset.json` | 统一 `UnifiedDataSet`：geometry / time / attributes / modality / semantic / render / quality |
| `outputs/demo/report.html` | 独立 HTML 报告：统计卡片、对象表、二维空间预览、三维数值预览、时间动态视图、事件日志 |
| `outputs/demo/manifest.json` | 输入字节哈希、规则哈希、引擎版本、输出内容哈希，可复现 |
| `outputs/demo/rules.json` | 生效的规则快照（含默认值） |

讲法：**“Agent 提规则（带证据/置信度），引擎执行；输出自带质量报告与可复现 manifest。”**

### 质量与治理演示（展示“不是简单读文件”）

```bash
# 缺坐标的样例：默认 3 个对象里 2 个无效；规则缺失策略 drop 后只剩 1 个
python -m geodataskills apply examples/sample_gaps.csv --out-dir outputs/demo-gaps --dataset-id demo-gaps --pretty
python -m geodataskills plan examples/sample_gaps.csv --coordinate-system EPSG:4326 --pretty
```

`plan` 输出中的 `needs_confirmation` 与 `warnings` 展示了“低置信度/缺失先问用户”的门控。

## 2. DSH Agent 演示（在 DSH 新会话里）

1. 在 Agent preset 选择器中选择 **GeoDatas analyst**（id: `geodata`）。
2. 直接描述任务：

   > 把 `examples/sample_points.csv` 接入成统一时空对象模型，坐标是 EPSG:4326，风险值 ≥ 70 才保留。规则先给我看再执行。

   预期：Agent 调用 `geodata_inspect` / `geodata_plan` → 展示字段与置信度 → 确认 → `geodata_apply` → `geodata_validate` → 给出产物路径与统计，而不会手写或改动数据。
3. 批处理演示：对 `examples/sample_batch.json` 说“先预检”，Agent 调用 `geodata_batch`（默认 `apply=false`），返回 `batch_report.json`；`needs_review` 源再交 subagent 复核。

对应工具：`geodata_inspect` · `geodata_plan` · `geodata_apply` · `geodata_validate` · `geodata_batch`。

## 3. 专业格式适配器（“多源异构”卖点）

```bash
python -m geodataskills apply examples/sample_points.gpkg --out-dir outputs/demo-gpkg --dataset-id demo-gpkg
python -m geodataskills apply examples/sample_grid.tif   --out-dir outputs/demo-tif  --dataset-id demo-tif
python -m geodataskills apply examples/sample_cloud.laz  --out-dir outputs/demo-laz  --dataset-id demo-laz
python -m geodataskills apply examples/sample_points.shp --out-dir outputs/demo-shp  --dataset-id demo-shp
python -m geodataskills apply examples/sample_places.kml --out-dir outputs/demo-kml  --dataset-id demo-kml
```

| 格式 | 看点 |
|---|---|
| GeoPackage | sqlite3 + WKB 直读，多图层属性，SRS 标签自动识别（无需额外依赖） |
| GeoTIFF | footprint 多边形 + 尺寸/波段/CRS/transform + band 抽样统计（需 `rasterio`） |
| LAS/LAZ | 点数、分类计数、强度范围、CRS、抽样点云几何（需 `laspy`/`lazrs`） |
| Shapefile | 点/线/面/Multi* + DBF 属性 + `.prj` CRS（需 `pyshp`） |
| KML/KMZ | Placemark 几何 + ExtendedData/时间文本 + WGS84（无需额外依赖） |

## 4. 真实 CRS 投影演示

在规则文件里加入：

```json
{ "crs": { "source": "EPSG:4326", "target": "EPSG:3857", "always_xy": true } }
```

```bash
python -m geodataskills apply examples/sample_points.csv \
  --coordinate-system EPSG:4326 --rules outputs/rules-3857.json \
  --out-dir outputs/demo-3857 --dataset-id demo-3857 --pretty
```

看点：`geometry.spatial_ref` 变成 `EPSG:3857`、坐标/bbox 重算、报告出现 `crs_transformed` 事件；未设置 `crs.target` 时不会发生投影。

## 5. 多源批处理 + 复核队列演示

```bash
# 默认只预检：每源 plan.json + batch_report.json；不做任何转换
python -m geodataskills batch examples/sample_batch.json --out-dir outputs/demo-batch --pretty

# 用户确认后：只自动执行没有 needs_confirmation 的源；cityjson 留在 needs_review
python -m geodataskills batch examples/sample_batch.json --out-dir outputs/demo-batch-applied --apply --pretty

# 为 workflow 工具生成参数（默认只选 needs_review 源）
node dsh/workflows/build-args-from-batch.mjs outputs/demo-batch/batch_report.json \
  --out outputs/demo-batch/workflow-args.json
```

在本会话/支持 `workflow` 工具的会话里，用 `dsh/workflows/geodata-batch-review.workflow.js` 作为 `script`、上一步的 JSON 作为 `args`，即可把 needs_review 源交给子 agent 只读复核（每波 ≤8 个），返回结构化问题。

## 6. 适合展示的六类用途

| 用途 | 演示场景 | 展示的证据 |
|---|---|---|
| 数字孪生 / Web3D 数据接入 | 把不动产 CSV、管线 GeoPackage、地形 GeoTIFF、激光点云、KML 兴趣点接入为统一对象模型 | 一张 dataset.json 里的 geometry/time/modality/semantic/render/quality |
| 数据治理与验收 | `sample_gaps` 缺值检测、坐标反转警告、必填/过滤/单位换算 | quality.warnings、report.events、HTML 报告 |
| AI 辅助数据接入 | DSH 里一句中文需求 → inspect/plan 证据 → 确认 → apply/validate | Agent 不直接改数据，只出规则；低置信度必须确认 |
| 行业规则批处理 | 多源批次预检、复核队列、subagent 只读复核 | batch_report.json、workflow 结构化结果、子 agent 问题汇总 |
| 平台嵌入 / OEM | Python API、CLI、DSH Host 工具、workflow 模板 | `pip install -e .` 后即可用；工具层是独立 bundle |
| 质量回归与可复现交付 | `pytest`、24 个 golden 用例、manifest 哈希对比 | 110 passed + manifest content_sha256 可复算 |

## 7. 演示时的“红线”话术

- 当前 `CityJSON / 3D Tiles / glTF` 仍为 metadata-only，不要声称已深度转换。
- `--coordinate-system` 只是源 CRS 标签；只有设置了 `rules.crs.target` 才做真实投影（水平 2D，保留 z）。
- GeoTIFF 只输出 footprint + 元数据/统计，不嵌入像素；点云只输出抽样点（默认 ≤5000，并在 `attributes.sample` 标注）。
- 不要手改 `dataset.json` 的数值；改规则并重新 apply，再用 `validate` 校验。
