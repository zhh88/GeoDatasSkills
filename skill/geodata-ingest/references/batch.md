# 多源批处理与 subagent 分工

当用户一次给了多个数据源、一个目录或一个批次清单时，**不要**把所有 inspect/plan 结果都塞进主 Agent 的上下文。用“确定性预检 + 主 Agent 汇总 + 每源一个 subagent 复核 + 用户确认后再 apply”的模式。

## 1. 确定性预检（不调用 LLM，不自动写结果）

```bash
python -m geodataskills batch <batch.json 或目录> --out-dir <out-dir> --pretty
```

- 默认只做 `plan`：每个源写入 `<out-dir>/<source-id>/plan.json`，并写出 `<out-dir>/batch_report.json`。
- 只有 `--apply` 时才会执行转换，并且**只转换 `needs_confirmation` 为空的源**；其他源保持 `needs_review`。
- `status` 含义：`ready`（可执行）、`needs_review`（等用户确认）、`applied`（已执行并验证）、`failed`（错误信息在 `error`）。
- DSH 中对应工具：`geodata_batch`（`apply` 默认 false）。

### 批次清单格式

```json
{
  "batch_id": "city-a-2026",
  "coordinate_system": "EPSG:4326",
  "sources": [
    { "id": "points", "source": "points.csv" },
    { "id": "parcels", "source": "parcels.gpkg" },
    { "id": "risk", "source": "risk.csv", "rules": { "filters": [{"field": "risk", "op": "gte", "value": 70}] } }
  ]
}
```

- 清单里的相对 `source` 路径相对于**清单文件所在目录**解析；也可以直接传一个目录，引擎会扫描支持的扩展名。
- 每个源可以单独指定 `coordinate_system`、`rules`；顶层提供默认值。
- 当前支持扩展名：csv/tsv/json/geojson/wkt/gpx/gpkg/tif/tiff/las/laz/kml/shp/glb/gltf。metadata-only 类型会进入 `needs_review`。

## 2. 主 Agent 的角色

1. 运行批次预检（或 `geodata_batch` 工具），只读 `batch_report.json` 的摘要与每个源的 `needs_confirmation`。
2. **为每个 `needs_review` 源（或每批最多 8 个源）发一个 subagent**，把源路径、`plan.json` 路径和下面的提示词交给它。不要让 subagent 之间共用同一个 out-dir 写操作。
3. 汇总 subagent 返回的问题/建议，向用户一次性提出确认问题（坐标字段、CRS、单位、必填、过滤等）。
4. 用户确认后：把确认后的规则写入对应源，运行 `geodata_apply`（或 `python -m geodataskills apply ... --rules ...`），再 `geodata_validate`。
5. 汇总每个源的 `object_count` / `invalid_objects` / `quality_warnings` 与产物路径。

## 3. Subagent 提示词模板（单源复核）

```text
你在处理 GeoDatasSkills 批次里的一个源，只负责提出“需要确认的问题”和规则草案，不要修改其他源。
源路径: <abs path>
已生成 plan: <abs path>/plan.json
请先阅读 plan.json（以及必要时调用 geodata_inspect 获取带证据的 schema 画像）：
- 总结 source_type、候选字段映射及证据/置信度、warnings、needs_confirmation；
- 只针对真正影响结果的歧义提出 1-3 个简短问题（例如坐标字段、CRS、单位、过滤/必填）；
- 给出你建议的 draft_rules 修改（如有）；不要编造样例里不存在的字段；
- 不要运行 apply，不要写 dataset；返回精简 JSON：
  {"source_id": "...", "summary": "...", "questions": [...], "suggested_rule_changes": {...}}
```

主 Agent 收到所有 subagent 的 JSON 后合并问题，再向用户确认。

## 4. 用户确认后的应用

- 规则可直接作为工具参数传给 `geodata_apply`（会保存为 job 的 `rules.json`）；或保存为文件后调用 CLI。
- 也可以运行 `python -m geodataskills batch <清单> --out-dir <out> --apply`，让**没有待确认项**的源自动执行、其余留在 review 队列。
- 必须对已执行源运行 `geodataskills validate <job>/dataset.json --manifest <job>/manifest.json`。
- 不要手改 `batch_report.json` 或 `dataset.json` 来“修复”结果。

## 5. 并发与失败处理

- DSH subagent 并发上限为 8；更多源分批处理。确定性的 `batch` 命令本身串行执行，避免写冲突。
- 某个 subagent 失败或某个源 `failed`：不影响其他源；把错误摘要给用户，不要悄悄跳过。
- 任何源被标为 metadata-only 或缺乏必要依赖时，在最终汇总中明确说明限制。

## 6. geodata preset 与 DSH workflow 模板

- **geodata preset**（显示名 `GeoDatas analyst`）：由 `dsh/geodata-bundle` 声明，包含空间数据接入的角色定位、`geodata_*` 工具、文件/终端/skill/subagent/workflow 能力（不含 web 工具）。在新会话的 Agent preset 选择器里选择 `geodata` 即可按本 Skill 的流程工作。
- **workflow 模板**（大量 `needs_review` 源、且用户明确要求 workflow/大规模多 Agent 编排时）：
  - 脚本正文：`dsh/workflows/geodata-batch-review.workflow.js`；经 DSH `workflow` 工具调用，`meta.name = geodata-batch-review`。
  - 参数生成：`node dsh/workflows/build-args-from-batch.mjs <batch_report.json> --out <args.json>`（默认只选 `needs_review` 源；`--all` 全选）。
  - 返回：`{ total, reviewed, failed, aggregatedQuestions, reviews[] }`，每个 review 含 `source_id, ok, summary, questions, suggested_rule_changes`。
  - 模板默认把源分成每波最多 8 个的波次；单个子 agent 失败会标记为该源 `ok:false`，不会让整个批次静默失败。
  - 复核完成后仍需主 Agent 汇总问题向用户确认，确认后才 apply。完整说明见 `dsh/workflows/README.md`。
