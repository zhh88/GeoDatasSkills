# P0 技术升级：严格规则、质量门禁、血缘重放与流式体检（v0.11.0）

本轮把“演示级可用”往前推了一步：**规则先校验、数据过门禁、每个对象有来源行、任务可重放可 diff、超大 CSV 的 inspect/plan 不再整份读入内存**。

> 版本：`geodataskills 0.11.0`；`UnifiedDataSet` schema **1.2**；RuleProfile / Manifest 仍为 `1.0`。  
> 测试：**104 passed + 32 subtests**；golden evals **24/24**；mapping eval **56/56**（10 案例）。

---

## 1. 规则严格校验

之前 `RuleProfile.from_dict()` 直接读取字段，错误像 `KeyError: 'field'` 或悄悄忽略未知键。现在：

- 先按 `src/geodataskills/schemas/rule-profile-v1.schema.json` 校验（无第三方依赖的子集校验器；有 `jsonschema` 时数据集校验仍用完整 Draft 2020-12）。
- 失败抛 `RuleValidationError`（`ValueError` 子类，`code="E_RULE_INVALID"`），`errors` 是 `[{path, message}]`。
- CLI 新命令：

```bash
geodataskills validate-rules rules.json --pretty
# 无效 -> exit 1，返回 structure errors，例如
# {"path": "$.fields.x", "message": "expected type string"}
```

示例：

```json
{"fields": {"x": 3}, "filds": {"x": "lng"}}
```

```
RuleValidationError: Invalid RuleProfile: $.fields.x: expected type string; $.filds: additional property is not allowed
```

覆盖：错误类型、未知属性、非法 enum / pattern、越界数值（`quality_gate.max_invalid_ratio` 必须在 0..1）等。

---

## 2. 数据质量门禁

### 2.1 新规则段

```json
{
  "schema_version": "1.0",
  "quality_gate": {
    "max_invalid_ratio": 0.0,
    "max_warning_count": 5,
    "require_unique_ids": true,
    "fail_on_violation": true
  }
}
```

- `max_invalid_ratio` / `max_warning_count` 为 `null` 时不启用；
- `require_unique_ids` 默认 `true`（一直计算，除非显式 false）；
- `crs_consistent` 一直计算（混合 CRS 标签会 fail）；
- `fail_on_violation`：默认 `false`。为 `true` 时：
  - `apply_job()` 返回 `status: "gate_failed"`，`quality_gate.passed=false`、`failed_checks=[...]`；
  - `geodataskills apply ...` 退出码 **2**（仍写出 dataset / report / manifest 以便定位问题）；
  - `batch --apply` 把该源标为 `failed` 并在 `error` 里写失败检查项。

### 2.2 结果在哪

- `dataset.json → report.quality_gate`
- `manifest.json → output.quality_gate`
- `apply` / `apply_job` 返回值带 `quality_gate`（`passed`、`enforced`、`failed_checks`、`checks[{id,passed,actual,limit,...}]`、`metrics{object_count,invalid_count,invalid_ratio,warning_count,duplicate_id_count,crs_labels}`）。

### 2.3 新增几何校验

纯 Python 实现（无强制依赖），硬错误会把 `quality.valid` 置为 false：

- 坐标出现 non-finite（NaN / Infinity）或非数值；
- `point` 不是单个位置；`line` / `trajectory` 少于 2 个位置；
- polygon 无环、环少于 4 个位置、环未闭合；
- polygon 环自相交（顶点数 ≤ 256 时检查，避免大环 O(n²)）；
- 原有坐标范围 / 经纬度反转 / 时间合法性的软警告保留。

> 自相交等拓扑检查有意保守：只报确定的结构性错误，不替用户“修复”几何。

---

## 3. 行级血缘、replay 与 diff

### 3.1 血缘

每个对象新增：

```json
"lineage": {"source_row": 0, "transforms": ["field_mapping", "crs_transform:EPSG:4326->EPSG:3857"]}
```

- `source_row`：原始记录 / Feature 的 0-based 序号（经过 filter/drop 后仍对应原输入行）；
- `transforms`：作用于该对象的确定性阶段（`field_mapping`、`unit_conversion`、`attribute_projection`、`dedupe_points`、`close_polygons`、`modality_binding`、`crs_transform:...`）。

### 3.2 Replay

`apply_job` 现在写 `job.json`（绝对 source 路径、coordinate_system、dataset_id、output_mode、html、rules_provided、rules_path）。

```bash
geodataskills replay outputs/walkthrough/points-job --pretty
# -> {"match": true, "expected_content_sha256": "...", "actual_content_sha256": "..."}
```

- 用 `job.json` + `rules.json` + 源文件重新运行；
- 默认在临时目录运行，不动原 artifacts；
- `--out-dir` 可保留重放产物；
- `content_sha256` 不一致 → exit 1；
- 注意：需要 v0.11.0+ 生成的 job；源文件被移动/修改会失败或 mismatch。

### 3.3 Diff

```bash
geodataskills diff jobA jobB --limit 50 --pretty
```

返回：

- manifest 的 `content_equal`、`input_equal`、`rules_equal` 与两侧哈希；
- 对象级 `added_ids`、`removed_ids`、`changed[{id, fields}]`（如只改了 `attributes` 或有 `lineage` 变换）；
- `metadata_changes`（dataset_id / schema_version / statistics / bounds / time_range）。

> 比较时仍排除易变的 `source.imported_at`。

---

## 4. 流式 inspect / plan（CSV / TSV）

- `inspect_source()` / `plan_rules()` 对 CSV/TSV 走有界流式路径：**只保留前 2000 行**用于 schema / 候选映射，但逐行扫描完整文件得到准确 `record_count`。
- 输出新增：`streamed: true`、`analyzed_records`、`sampled`；`schema.total_records` 为扫描到的总行数；`sample_rows` 仍只有前几条。
- 200k 行 / 22 MB 合成 CSV 实测（详见 [benchmarks/STREAMING_BASELINE.md](../benchmarks/STREAMING_BASELINE.md)）：`inspect` 1.745s、tracemalloc 峰值 **1.62 MB**；`plan` 2.786s、峰值 **1.59 MB**。
- 重新运行：`python benchmarks/bench_streaming.py --rows 200000 --pretty`。
- **已知边界（v0.11.0）**：当时流式只覆盖 `inspect`/`plan`；v0.12.0 已新增 `stream-apply`（见 [docs/STREAM_APPLY.md](STREAM_APPLY.md)）。其他格式（JSON/GeoJSON/专业格式）仍走原有加载器。

---

## 5. 字段映射评测集（置信度校准起点）

- 文件：`evals/mapping_cases.json`（10 个案例，56 个角色），`evals/run_mapping_eval.py`。
- 命令：

```bash
python evals/run_mapping_eval.py --pretty
```

- 输出：逐案例 `expected/actual/correct/confidence/bucket`、总 accuracy、`by_confidence` 分桶准确率、额外映射（extra_mappings）。
- 当前基线：**56/56 正确，0 extra mappings**；`>=0.9` 桶 50/50，`0.7–0.9` 桶 4/4，`0.45–0.7` 桶 2/2。
- 顺带修复了两个真实误映射：`modality` 曾被 `y` 别名截成 y 字段，`type` 字段也曾被识别为 y；现在 `x`/`y`/`z`/`id` 这类短 ASCII 别名必须整词匹配（`sensor_x`、`object_id` 可以匹配），数值启发式也不会把同一个字段同时选作 x 和 y。
- **诚实提醒**：置信度目前是启发式分数（0.95/0.75/0.55/0.45），还不是统计校准后的概率；本评测提供分桶基线，后续需更多带标注样例再校准阈值。

---

## 6. 兼容性与迁移

- `geodataskills 0.11.0`；`UnifiedDataSet` schema_version `1.2`（新增可选 `lineage` 与 `report.quality_gate`）。
- RuleProfile / Manifest 版本不变（`1.0`）；旧 RuleProfile JSON 无需改动即可通过（新 `quality_gate` 可选）。
- 旧的 `1.1` 数据集仍按 major `1.x` 兼容读取；重新 apply 会写 `schema_version: "1.2"` 与新的 `content_sha256`（内容因新增血缘与门禁结果而改变，这是预期变化）。
- 新增模块：`errors.py`、`gate.py`、`geometry_checks.py`、`streaming.py`、`provenance.py`。
- 测试：`104 passed + 32 subtests`；`evals/run_evals.py` 24/24。
