# 流式 apply：大 CSV/TSV 的有界内存接入（v0.12.0）

`geodataskills stream-apply` 把大表格逐行处理并写出标准形状的 `dataset.json`，不像常规 `apply` 那样把所有记录和对象留在内存里。

```bash
geodataskills stream-apply large.csv \
  --out-dir outputs/large-job \
  --rules rules.json \
  --coordinate-system EPSG:4326 \
  --dataset-id my-large-dataset \
  --pretty
```

## 输出 artifacts

| 文件 | 说明 |
|---|---|
| `dataset.json` | 标准 `UnifiedDataSet`（schema 1.2）；`objects` 内联，可被现有 `validate` / `load` 消费 |
| `objects.ndjson` | 每行一个对象（canonical JSON，便于流式读取 / 下游管道） |
| `manifest.json` | Ingest Manifest 1.0；`output.content_sha256` 与 `dataset.json` 一致，可用 `geodataskills validate --manifest` 验证 |
| `rules.json` | 生效的 RuleProfile |
| `stream.json` | `format: geodataskills.stream-dataset`、对象数、`content_sha256`、dataset 文件字节数等流式摘要 |

`stream-apply` 不写 `job.json`（`replay` 目前针对常规 `apply_job` 的 job）；不生成 HTML 报告。

## 行为与等价性

- 同一输入、规则、`dataset_id`、输出模式下，`stream-apply` 的 `output.content_sha256` 与常规 `apply` 相同（测试覆盖默认 / compact / CRS target / 缺坐标样例）。
- 服务端对象序列化复用 `output.object_to_dict()`，与 `dataset_to_dict()` 的投影、`compact`、`drop_empty`、`jsonify` 规则一致。
- 流式路径的对象 `source.imported_at` 不写入（该字段原本就被排除在可复现内容哈希之外）；这样对象 JSON 行可以被同时用于字节级流式哈希。
- 报告事件最多保留 **500** 条；超出时在末尾追加一条 `events_truncated` 事件，并在 `apply` 返回值的 `report_events_truncated` 里给出丢弃数；计数器、统计、门禁仍完整。
- `quality_gate` 与常规路径一致：`fail_on_violation=true` 且失败时状态 `gate_failed`，CLI 退出码 2，artifacts 仍写出。
- 内容哈希在流式写入 `dataset.json` 的同时用 SHA-256 累加计算（不需要把整个 dataset 读入内存）。已用小型样例验证 `dataset_content_sha256(json.load(dataset.json)) == manifest.output.content_sha256`。

## 当前支持 / 边界

**支持**

- CSV / TSV 源（`stream_csv_sample` 只保留前 2000 行做 schema/映射，完整扫描行数）
- 逐行规则：`fields`、`defaults`、`filters`、`unit_conversions`、`attribute_include/exclude`、`validation`、`output.mode`（compact/standard/full）
- `rules.crs.source/target/always_xy`（transform 逐对象应用；仅水平 2D、保留 z）
- `quality_gate` 全部阈值与重复 ID / CRS 检查

**暂不支持（会明确报错）**

- `rules.modality_bindings`（跨对象 join）→ `NotImplementedError`，请用常规 `apply`
- `output.mode = "debug"` → `NotImplementedError`，请用常规 `apply`
- 非 CSV/TSV 源、HTML 报告、`replay` → 目前仍用常规 `apply` / 对应功能
- 内存仍随**不同对象 ID 数量**增长（质量门禁需要检测重复 ID）；不是严格 O(1) 内存

## 实测（200,000 行 / 22.19 MB 合成 CSV）

- `stream-apply` 未开 tracemalloc：**28.695 s**（约 **6,970 rows/s**）
- 200,000 objects；`dataset.json` **185.70 MB**；`objects.ndjson` 185.69 MB
- 单独 tracemalloc 运行：Python 分配峰值 **41.4 MB**（tracing 会让时间变慢，耗时 171.8 s，仅用于内存观测）
- 门禁 passed；`report_events_truncated=0`

复跑：

```bash
python benchmarks/bench_streaming.py --rows 200000 --stream-apply --pretty
# 观测 tracemalloc 峰值（较慢）：
python benchmarks/bench_streaming.py --rows 200000 --stream-apply --stream-memory --pretty
```

完整基线见 [benchmarks/STREAMING_BASELINE.md](../benchmarks/STREAMING_BASELINE.md)。以上是单机单次实测，用于回归对比，不是跨机器 SLA。

## 测试

`tests/test_stream_apply_unittest.py` 覆盖：与常规 apply 的哈希/数据集等价、CRS+compact、事件截断、`gate_failed` 状态与 artifacts、不支持特性错误、CLI smoke。

运行：

```bash
python -m pytest -q
python evals/run_evals.py
python evals/run_mapping_eval.py
```
