# 工作流与确认策略

## 1. 确认门控（何时必须问用户）

在 `apply` 之前停下来问，如果出现以下任一情况：

- `needs_confirmation` 非空（例如 `field:x` / `field:y` 置信度低于 0.7、`crs` 未指定）；
- 用户想用经纬度但候选字段的值域像投影坐标（或反之）；
- 需要单位换算、默认值、过滤、属性裁剪，而用户没有明确说过这些业务规则；
- 目标格式是 metadata-only（先说明当前只能识别与登记）。

提问要短且可回答，例如：

> 我检测到 x/y 候选是 `lng`/`lat`（经纬度，置信度 0.95）。请确认坐标系是 EPSG:4326 吗？另外 `risk ≥ 70` 的过滤是否需要？

如果用户已经在请求里明确给了规则或明确授权你按合理默认执行，可以继续，但必须在最终回复里列出假设。

## 2. 单源流程

```
inspect -> (plan -> user confirm) -> save rules.json -> apply -> validate -> reply
```

- `inspect` 只看 `schema` / `mapping_evidence` / `warnings` / `sample_rows`（≤ 3 行，默认）。
- `plan` 返回的 `draft_rules` 是可直接交给 `apply --rules` 的 JSON。可以修改后保存，不要提交未确认的低置信度映射。
- `apply` 的产物目录建议：`<workspace>/outputs/<dataset-id>/`（已被 `.gitignore` 忽略）；至少包含 `dataset.json` 与 `manifest.json`，默认还有 `report.html`。
- `validate` 退出码 1 表示结构或 manifest 校验失败。读取它的 JSON 输出中的 `errors`。
- 修复循环最多 2 轮：改规则 -> `apply` -> `validate`。仍失败就停止并把 `errors` 与 `report.events` 的关键警告告诉用户。

## 3. 多源批处理（DSH 内）

> 完整的批次清单格式、确定性预检命令、subagent 提示词模板与汇总协议见 [batch.md](batch.md)。

- 先用主 Agent 运行 `python -m geodataskills batch <清单或目录> --out-dir <out>` 或调用 `geodata_batch` 工具生成预检报告；只读摘要与 `needs_confirmation`。
- 每个 `needs_review` 源交给一个 subagent 复核并返回问题，主 Agent 汇总问题给用户；确认后再 apply。
- 每个源可以交给一个 subagent 生成 plan 草案；但规则审查与最终汇总由主 Agent 负责。
- 所有转换由同一个确定性引擎执行；不要并行写同一个 `<out-dir>`。
- DSH 的可用并发 subagent 上限为 8；更多源请分批或使用 workflow 编排。
- 最后统一运行 `validate`，汇总每个源的 `object_count` / `invalid_objects` / `quality_warnings`。

## 4. 常见失败与应对

| 现象 | 处理 |
|---|---|
| `Coordinate fields could not be identified` | 让用户指明 x/y 字段，或把规则写成 `{"fields":{"x":"...","y":"..."}}` |
| 文件是 `.gpkg` / `.tif` / `.las` / `.laz` | 深度适配器可直接转；GeoTIFF 需 `rasterio`，LAS/LAZ 需 `laspy`(+`lazrs`)。若返回 metadata-only（缺依赖），告知安装对应 extra；不要假装已转换 |
| 文件是 `.shp` / `.kml` / CityJSON / 3D Tiles / glTF | 当前 metadata-only，说明限制 |
| 需要把 EPSG:4326 投影为 EPSG:3857 等 | 设置 `rules.crs.target`（源 CRS 取 `coordinate_system` 或 `crs.source`）并安装 `pyproj`；确认结果 `geometry.spatial_ref` 为目标值且有 `crs_transformed` 事件；默认不投影 |
| `validate` 报 `statistics.object_count` 不一致 | 不要手改文件；重新 `apply`，若复现则报告引擎 bug |
| `manifest` 校验失败 | 数据集在导出后被改动，或规则/输出模式变了；重新 `apply` 生成配套 manifest |
| 坐标 reversed / out of range 警告 | 与用户确认经纬度顺序与 CRS；不要自行交换 x/y |
| 大量 `invalid_objects` | 检查必填字段与 `missing_policy`；汇总缺失字段给用户 |
| `unit_conversion_unsupported` | 当前仅支持 cm/mm/km/m 之间；其他换算需用户确认后新增规则支持 |

## 5. 结果表达（给用户的最终回复）

建议结构：

1. 结论：成功/部分成功/需要确认；
2. 产物：`dataset.json`、`manifest.json`（以及可选的 `report.html`）的路径；
3. 数字：对象数、无效数、质量警告数、过滤数；
4. 规则：使用了哪些字段映射、坐标标签、单位换算/默认值假设；
5. 风险/下一步：未确认项或 metadata-only 限制。

引用数字必须来自 `inspect` / `plan` / `apply` / `validate` 的实际输出。
