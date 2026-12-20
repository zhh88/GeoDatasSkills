# 产物与校验

## apply 的产物（job directory）

```
<out-dir>/
  dataset.json     # 导出数据（按 output.mode 投影，含 report / summary 等，取决于 output 规则）
  report.html      # 独立 HTML 报告（--no-html 时不生成）
  manifest.json    # Ingest Manifest v1：可复现哈希与统计
```

CLI 只打印摘要 JSON，例如：

```json
{
  "status": "ok",
  "job_dir": "outputs/demo",
  "artifacts": {"dataset": ".../dataset.json", "report": ".../report.html", "manifest": ".../manifest.json"},
  "dataset_id": "demo",
  "objects": 3,
  "invalid_objects": 0,
  "quality_warnings": 0
}
```

不要把 `dataset.json` 全文输出到聊天里；需要时读摘要或抽样。

## 版本化 JSON Schema（src/geodataskills/schemas/）

| 文件 | 描述 |
|---|---|
| `unified-dataset-v1.schema.json` | `UnifiedDataSet` 导出契约；`compact` 模式可能省略 `source`，schema 允许可选字段缺省 |
| `rule-profile-v1.schema.json` | `RuleProfile` 输入契约，所有 section 可省略 |
| `ingest-manifest-v1.schema.json` | 可复现清单契约 |

可用 `python -m geodataskills schemas --out <dir>` 导出到任意目录；安装 `jsonschema` 时 `validate` 会做完整 Draft 2020-12 校验。

## manifest 字段

- `manifest_version`: `"1.0"`
- `engine`: `{"name": "geodataskills", "version": "0.8.0"}`
- `generated_at`: UTC ISO 时间（每次不同，不影响内容哈希）
- `dataset_id`
- `schema_version`, `rule_schema_version`
- `input`: `{"kind": "file|inline|path", "name"?, "bytes", "sha256"}` —— 文件按原始字节哈希
- `rules`: `{"sha256": <有效 RuleProfile 的规范 JSON 哈希>, "provided": bool}`
- `output`: `{"content_sha256": <dataset.json 内容的规范 JSON 哈希>, "objects", "invalid_objects", "warnings", "path"?}`

`content_sha256` 计算的是**内容**（键排序、无多余空白）而不是文件字节，所以排版（缩进）不影响校验。

## validate 做什么

- 检查 `dataset_id`、`schema_version`（主版本必须为 1）、`objects` 基本结构、`statistics.object_count` 与对象数一致；
- 可选：用 JSON Schema Draft 2020-12 做完整校验（需要 `jsonschema` 可选依赖）；
- 传 `--manifest` 时比较 `output.content_sha256`；不一致 -> `valid: false`，退出码 1。

> 注意：`validate` 是结构与一致性检查，不是数据质量审查。质量信息看每个对象的 `quality.warnings` 与 `report.events`。
