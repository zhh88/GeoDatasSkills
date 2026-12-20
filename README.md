# GeoDatasSkills

GeoDatasSkills 是一个“多源空间数据接入 Skill”的参考实现，用于将空间数据、多模态数据、时空数据转换成统一的浏览器端时空对象模型。

它的定位不是简单读取文件，而是一个多源异构数据转换引擎：

```text
格式识别
→ 字段识别
→ 空间几何解析
→ 时间维度统一
→ 多模态内容绑定
→ 语义字段映射
→ 坐标质量检查
→ 数据质量校验
→ 统一时空对象模型
```

> **能力边界（v0.12.0）**：深度转换支持 CSV / TSV / JSON / GeoJSON / WKT / GPX / 轨迹 / 传感器时序；**GeoPackage**（内置 sqlite3 + WKB）、**GeoTIFF**（可选 `rasterio`）、**LAS/LAZ 点云**（可选 `laspy` + `lazrs`）、**Shapefile**（可选 `pyshp`）、**KML/KMZ**（标准库）为深度适配器。CityJSON / 3D Tiles / glTF 仍为**元数据登记（metadata-only）**。默认 `--coordinate-system` 是源 CRS 标签；在规则中设置 `crs.target` 且安装 `pyproj` 时可做**真实坐标投影**（仅水平 2D，保留 z；不会默认重投影）。字段自动推断基于别名表 + 数值范围启发式，低置信度结果需要确认。
>
> **v0.11.0 P0 升级**：[docs/P0_UPGRADE.md](docs/P0_UPGRADE.md) — 规则 JSON Schema 严格校验 + 结构化错误、`quality_gate` 质量门禁（几何/重复 ID/CRS/阈值）、行级 `lineage`、`replay`/`diff`、CSV/TSV 流式 inspect/plan、mapping benchmark。
>
> **v0.12.0 流式 apply**：[docs/STREAM_APPLY.md](docs/STREAM_APPLY.md) — `geodataskills stream-apply large.csv --out-dir job/` 有界内存处理 CSV/TSV，写 `objects.ndjson` + 标准 `dataset.json` + 等价 content hash 的 `manifest.json`。常规 `apply` 保持原行为。

## 30 秒看懂

![GeoDatasSkills 主演示路径：inspect → plan → apply → validate](docs/assets/demo-pipeline.png)

▶ [观看 13 秒演示视频（MP4）](docs/assets/demo-walkthrough.mp4) · [GIF 预览](docs/assets/demo-walkthrough.gif) · [完整示例手册](docs/DEMO.md) · [教程作品集 00–04](docs/PORTFOLIO.md)

图中数字来自真实运行：`python examples/demo_walkthrough.py`（inspect → plan → apply → validate，3 个对象、0 个无效、6 个模态绑定）。教程含地图可视化（`docs/assets/demo-map.png`）与真实 `report.html` 截图（`docs/assets/demo-report.png`）。

## 免费多源数据接入体检（网页入口）

一个本地运行的落地页：上传一个文本样例（CSV / JSON / GeoJSON / WKT / GPX / KML 等），立即用真实 `inspect` + `plan` 返回字段画像、候选映射证据、质量警告、待确认项与 `draft_rules.json`。

```bash
python tools/healthcheck_server.py --port 8788
# 打开 http://127.0.0.1:8788/
```

说明与边界见 [docs/checkup/README.md](docs/checkup/README.md)。页面只在本机处理上传内容，默认只监听 `127.0.0.1`。

## 适用数据

- CSV / TSV 表格空间数据
- JSON 对象数组
- GeoJSON Feature / FeatureCollection
- WKT 点、线、面
- GPX-like 轨迹
- GeoPackage 要素（点/线/面及 Multi*）、GeoTIFF 栅格元数据与 footprint、LAS/LAZ 点云（头统计 + 抽样点）
- Shapefile（点/线/面要素 + `.prj` CRS，需可选 `pyshp`）、KML/KMZ（Placemark：点/线/面/MultiGeometry + ExtendedData，无额外依赖）
- CityJSON / 3D Tiles / glTF 元数据识别（metadata-only）
- 轨迹数据
- 传感器时序数据
- 图片、视频、文本、文档等多模态元数据
- API 返回的空间对象

## 安装与运行

开发模式安装：

```bash
pip install -e ".[dev]"
```

CLI 示例：

```bash
geodataskills examples/sample_points.csv --out outputs/sample_dataset.json
geodataskills examples/sample_geojson.json --pretty
geodataskills examples/sample_points.csv --rules examples/sample_rules.json --output-mode compact --pretty
```

> 如果 Python 的脚本目录不在 PATH 中，可用 `python -m geodataskills` 代替 `geodataskills`。

Python API：

```python
from geodataskills import GeoDataIngestionSkill

skill = GeoDataIngestionSkill()
dataset = skill.ingest("examples/sample_points.csv")

print(dataset.statistics.object_count)
print(dataset.bounds)
print(dataset.objects[0].geometry)
```

规则驱动接入：

```python
dataset = skill.ingest(
    "examples/sample_points.csv",
    rules={
        "fields": {
            "x": "lng",
            "y": "lat",
            "z": "height",
            "value": "risk",
            "type": "type",
            "time": "time",
            "image": "photo",
            "text": "description"
        },
        "defaults": {
            "z": 0,
            "type": "unknown"
        },
        "filters": [
            {"field": "risk", "op": "gte", "value": 70}
        ],
        "validation": {
            "required": ["x", "y"],
            "missing_policy": "invalid"
        },
        "output": {
            "mode": "standard",
            "drop_empty": True,
            "include_report": True
        }
    }
)

print(dataset.report)
```

## 统一模型

核心输出为 `UnifiedDataSet`：

```python
UnifiedDataSet(
    dataset_id="...",
    objects=[UnifiedSpatialObject(...)]
)
```

每个对象包含：

- `source`：数据来源
- `geometry`：点、线、面、体、轨迹、网格、点云等几何
- `time`：时间点、时间区间或时间序列
- `attributes`：业务属性
- `modality`：图片、视频、文本、传感器、文档等内容
- `semantic`：分类、标签、事件类型和关联关系
- `render`：后续三维建模和渲染提示
- `quality`：坐标、时间、字段完整性和可信度
- `report`：字段识别、过滤、缺省补充、无效数据等转换报告

## v0.2 规则能力

GeoDatasSkills v0.2 开始支持“输入-规则-输出”主链路：

- 字段覆盖：用户可以显式指定 `x/y/z/time/value/type/image/text` 对应字段。
- 缺省值：缺少高度、分类、数值等字段时可按规则补充。
- 筛选：支持 `eq/ne/gt/gte/lt/lte/in/not_in/exists/missing`。
- 必填校验：支持缺字段标记无效或直接丢弃。
- 输出模式：支持 `compact / standard / full / debug`。
- 转换报告：记录输入数量、输出数量、过滤数量、修复数量、字段决策和事件日志。
- Schema 画像：自动扫描字段类型、缺失数量、示例值、数值范围。
- 嵌套 JSON 展平：支持 `location.lng`、`metrics.risk` 等点路径字段。
- 坐标质量检查：检测经纬度越界、疑似经纬度反转、零坐标等问题。
- 多模态绑定：支持按对象 ID 或空间最近邻将图片、文本、视频、传感器记录绑定到空间对象。
- 输出摘要：自动生成对象数、过滤数、修复数、模态数量、质量警告数和字段映射摘要。
- 数据治理：支持单位转换、属性白名单/黑名单、polygon 自动闭合、重复点清理、轨迹按时间排序。

嵌套 JSON 示例：

```bash
geodataskills examples/sample_nested.json --pretty
geodataskills examples/sample_polygon.wkt --pretty
geodataskills examples/sample_track.gpx --pretty
geodataskills examples/sample_points.csv --html-report outputs/report.html
```

## v0.8 可复现与 Agent 编排能力

- **版本化协议**：`UnifiedDataSet` 当前 `schema_version: "1.2"`（v0.11 新增可选 `lineage` 与 `report.quality_gate`；v0.9 新增 `point-cloud`），`RuleProfile`、`Ingest Manifest` 为 `1.0`。JSON Schema 位于 `src/geodataskills/schemas/`，可 `geodataskills schemas --out schemas/` 导出。
- **可复现 manifest**：记录输入字节哈希、有效规则哈希、引擎版本、输出内容哈希与统计；`--manifest` 写出。
- **确定性 Agent 流程**：`inspect`（schema 画像 + 候选映射证据）→ `plan`（带置信度的规则草案）→ 人工确认 → `apply`（job 目录：`dataset.json` / `report.html` / `manifest.json`）→ `validate`（结构与 manifest 校验）。
- **DSH Skill**：见 `skill/geodata-ingest/SKILL.md`。
- **修复**：`compact` 输出保留 `modality` 与 `semantic`；`.tif/.tiff` 根据内容判断 GeoTIFF 或普通图片；坐标反转警告去重；导出字典中的 bbox 统一为 JSON 数组。

Agent-oriented CLI：

```bash
geodataskills inspect examples/sample_points.csv --coordinate-system EPSG:4326
geodataskills plan examples/sample_points.csv --coordinate-system EPSG:4326
# 把 plan 输出里的 draft_rules 保存为 rules.json 后：
geodataskills apply examples/sample_points.csv --rules rules.json --out-dir outputs/demo
geodataskills validate outputs/demo/dataset.json --manifest outputs/demo/manifest.json
geodataskills schemas --out schemas/
```

规则由 Agent 带证据和置信度提出、由本仓库的确定性引擎执行；引擎不调用任何 LLM。

## v0.9 深度适配器、真实 CRS 投影、DSH Host 工具与批处理

- **GeoPackage 深度适配器**（`adapters/geopackage.py`）：标准库 sqlite3 + WKB 解码，支持点/线/面/Multi*，读取 SRS 标签（如 `EPSG:4326`），无额外依赖。
- **GeoTIFF 深度适配器**（`adapters/geotiff.py`，可选 `rasterio`）：输出 footprint 多边形（`geometry.type=polygon`）与栅格属性（宽高、波段、dtype、nodata、CRS、transform、overview、band 抽样统计等）；缺少 `rasterio` 时降级为 metadata-only。
- **点云深度适配器**（`adapters/pointcloud.py`，可选 `laspy` + `lazrs`）：LAS/LAZ 头统计、分类计数、CRS，以及 `geometry.type="point-cloud"` 的抽样点（默认最多 5000 点，抽样信息在 `attributes.sample` 中显式标注）；缺少依赖时降级为 metadata-only。
- **真实 CRS 投影**：`rules.crs = {"source":"EPSG:4326","target":"EPSG:3857","always_xy":true}`（`source` 可省，取 `coordinate_system`）。需要 `pyproj`；只做水平 2D 变换并保留 z；未设置 `target` 时不会重投影。示例：

  ```python
  dataset = skill.ingest(
      "examples/sample_points.csv",
      coordinate_system="EPSG:4326",
      rules={"crs": {"target": "EPSG:3857"}},
  )
  ```

- **DSH Host 工具 bundle**：`dsh/geodata-bundle/` 提供 `geodata_inspect` / `geodata_plan` / `geodata_apply` / `geodata_validate` / `geodata_batch` 五个工具（安装与验证见该目录 README；已在本机 DSH profile 安装并实测可用）。
- **多源批处理**：`geodataskills batch <batch.json|目录> --out-dir <out>`（默认只预检；`--apply` 只自动执行没有 `needs_confirmation` 的源），配合 Skill 的 subagent 协议使用。
- **可选依赖**：`pip install -e ".[formats]"`（pyproj + rasterio + laspy + lazrs + pyshp）；`[dev]` 已包含全部用于跑完整测试。
- 合成样例：`examples/sample_points.gpkg`、`sample_grid.tif`、`sample_cloud.las/.laz`；生成脚本见 `examples/make_professional_samples.py`。

## v0.10 Shapefile/KML 适配器、geodata preset 与 DSH workflow 模板

- **Shapefile 深度适配器**（`adapters/shapefile.py`，可选 `pyshp`）：点/线/面/Multi*，DBF 属性（`.cpg` 编码识别，无 `.cpg` 时 UTF-8 → GBK 回退），`.prj` 经 pyproj 或正则得到 `EPSG:xxxx` 标签；缺少 `pyshp` 时降级 metadata-only。
- **KML / KMZ 深度适配器**（`adapters/kml.py`，无额外依赖）：标准库 `xml.etree` + `zipfile`；读取 Placemark 的 Point / LineString / Polygon / MultiGeometry，`name`/`description`/`ExtendedData`/`TimeStamp`，坐标按 WGS84 `EPSG:4326` 标注；KMZ 读取包内 `.kml`（优先 `doc.kml`）。
- **DSH `geodata` agent preset**：同一 bundle 的 `preset-geodata` 行（显示名 **GeoDatas analyst**，`id: geodata`，roster order 6），角色为确定性空间数据接入 Agent，内置 geodata-ingest Skill 引用、geodata_* 工具（Host 级）、文件/终端/子 agent/workflow 能力；不加载 web 工具。可在新会话的 preset 选择器中选择它。
- **DSH workflow 模板**：`dsh/workflows/geodata-batch-review.workflow.js`——把批次中 `needs_review` 源按每波 ≤8 个扇出给 subagent 只读复核，结构化返回 summary/questions/suggested_rule_changes，并聚合问题；`build-args-from-batch.mjs` 从 `batch_report.json` 生成 args；已通过 Node 模拟测试并在本会话用 DSH `workflow` 工具实跑（2 个源，2 个 child 全部完成，0 失败）。见 `dsh/workflows/README.md`。
- **新增合成样例**：`examples/sample_points.shp/.dbf/.shx/.prj/.cpg`、`sample_polygons.shp`、`sample_places.kml`、`sample_places.kmz`。

## 专业格式适配策略

专业 GIS / 三维格式通常需要较重的可选依赖。GeoDatasSkills 会先完成格式识别；有深度适配器的格式按下列方式转换，其余保持 metadata-only 并在报告中给出依赖建议。

| 格式 | 状态 | 说明 |
|---|---|---|
| GeoPackage | **深度支持**（无额外依赖） | sqlite3 + WKB；要素级属性；SRS → `EPSG:xxxx` 标签 |
| GeoTIFF | **深度支持**（需 `rasterio`） | footprint 多边形 + 栅格元数据 + band 抽样统计 |
| LAS/LAZ | **深度支持**（需 `laspy`；LAZ 需 `lazrs`） | 头统计 + 点云抽样几何（`point-cloud`）+ CRS |
| Shapefile | **深度支持**（需 `pyshp`） | 点/线/面/Multi* + DBF 属性 + `.prj` CRS 标签 |
| KML/KMZ | **深度支持**（无额外依赖） | Placemark 几何 + ExtendedData/描述/时间文本 + WGS84 |
| CityJSON | metadata-only | 后续可解析 CityObjects |
| 3D Tiles | metadata-only | 后续可解析 tileset 层级 |
| glTF/GLB | metadata-only | 后续可解析 mesh 与节点 |

## 产品级可视化输出

可以导出独立 HTML 报告：

```python
dataset = skill.ingest("examples/sample_points.csv")
skill.export_html_report(dataset, "outputs/report.html")
```

报告包含：

- 处理统计卡片
- 对象表格
- 二维空间数据预览
- 三维数值柱状预览
- 时间动态视图
- 转换事件日志

数据治理规则示例：

```python
dataset = skill.ingest(
    rows,
    rules={
        "fields": {"x": "lng", "y": "lat", "z": "height_cm"},
        "unit_conversions": [
            {"field": "height_cm", "from_unit": "cm", "to_unit": "m"}
        ],
        "attribute_exclude": ["internal_note"],
        "geometry": {
            "close_polygons": True,
            "remove_duplicate_points": True,
            "sort_trajectory_by_time": True
        }
    }
)
```

多模态绑定示例：

```python
dataset = skill.ingest(
    "examples/sample_points.csv",
    rules={
        "modality_bindings": [
            {
                "source": "examples/sample_modalities.csv",
                "method": "id",
                "object_id_field": "id",
                "modality_id_field": "object_id",
                "modality_type_field": "modality",
                "uri_field": "uri",
                "content_field": "content",
                "time_field": "time"
            }
        ]
    }
)
```

## 模块结构

```text
src/geodataskills/
  models.py        # 统一数据模型
  detection.py     # 数据源格式识别
  fields.py        # 字段识别
  coordinates.py   # 坐标统一
  timeutils.py     # 时间统一
  parsers.py       # CSV / JSON / GeoJSON 解析
  normalize.py     # 标准化转换
  quality.py       # 数据质量校验
  skill.py         # Skill 主入口
  cli.py           # 命令行工具（legacy ingest + inspect/plan/apply/validate/schemas）
  versioning.py    # 版本常量与 schema_version 校验
  contracts.py     # JSON Schema 合约加载 / 导出 / 校验
  manifest.py      # 可复现 Ingest Manifest
  planner.py       # inspect / plan：schema 画像、候选映射证据、规则草案
  evals.py         # golden eval 运行器
  schemas/         # 版本化 JSON Schema（随包分发）

skill/geodata-ingest/   # DSH Skill（工作流、规则速查、产物说明）
evals/cases.json        # 公开 golden 用例（仅合成数据）
docs/OPEN-CORE.md       # 社区版 / 商业层边界
```

> 商业策略、定价假设、专利候选清单、商业许可 / NDA / 专利披露草案等内部材料由权利人私有保管，不随公开仓库分发（本地放在被 `.gitignore` 忽略的 `private/`）。

## 许可、商标与商业边界

- 社区内核采用 MIT，见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。
- 商业层（行业规则包、深度适配器商业增强、私有评测集、工作台等）不在此 MIT 仓库分发，见 [docs/OPEN-CORE.md](docs/OPEN-CORE.md)。
- “GeoDatasSkills”名称与标识的使用见 [TRADEMARK_POLICY.md](TRADEMARK_POLICY.md)；fork 请使用不同名称并注明非官方。
- 外部贡献请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [CLA.md](CLA.md)。
- 内部知识产权登记清单、商业许可 / NDA / 专利披露草案由权利人私有保管，不随公开仓库分发。

## 技术价值

GeoDatasSkills 可以作为 Web 端空间大数据三维建模系统的第一层能力。它将异构数据转换为统一模型后，后续可以稳定接入：

- 空间索引构建
- 建模规则生成
- 交互意图解析
- 局部三维模型生成
- 动态 LOD 调度
- 资源回收与性能监测

## 运行测试与回归

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python evals/run_evals.py --pretty
```

未安装为可编辑包时，可设置 `PYTHONPATH=src`（PowerShell：`$env:PYTHONPATH='src'`）后运行
`python -m unittest discover -s tests -p "test*.py" -v`。

- 单元测试位于 `tests/`。
- 公开 golden 用例位于 `evals/cases.json`，共 24 个场景：15 个基线 + GeoPackage / GeoTIFF / LAS / LAZ / CRS 投影 5 个 + Shapefile 点/面、KML、KMZ 4 个；需要可选依赖的用例在依赖缺失时会标记 `skipped`。
- DSH 工具层的纯 Node 测试：`node dsh/geodata-bundle/test/run.mjs`；workflow 模板测试：`node dsh/workflows/test/run.mjs`。
- 贡献规范与 CLA 见 [CONTRIBUTING.md](CONTRIBUTING.md)。
