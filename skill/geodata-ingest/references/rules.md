# RuleProfile 速查（schema_version 1.0）

完整 JSON Schema 见 `src/geodataskills/schemas/rule-profile-v1.schema.json`，可运行：

```bash
python -m geodataskills schemas --out schemas/
```

## 顶层字段（都可省略）

| 键 | 含义 | 例 |
|---|---|---|
| `schema_version` | 规则协议版本；当前为 `1.0` | `"1.0"` |
| `fields` | 角色到源字段的显式映射 | `{"x":"lng","y":"lat","value":"risk"}` |
| `defaults` | 缺值时的显式默认值（谨慎） | `{"z": 0, "type": "unknown"}` |
| `filters` | 行过滤（保留通过的行） | `[{"field":"risk","op":"gte","value":70}]` |
| `unit_conversions` | 属性单位换算 | `[{"field":"height","from_unit":"cm","to_unit":"m"}]` |
| `attribute_include` / `attribute_exclude` | 属性白/黑名单 | `["id","risk"]` |
| `geometry` | 几何治理开关 | `{"close_polygons": true, "remove_duplicate_points": true, "sort_trajectory_by_time": true}` |
| `crs` | 真实 CRS 投影（需可选 `pyproj`） | `{"source":"EPSG:4326","target":"EPSG:3857","always_xy":true}` |
| `modality_bindings` | 绑定图片/文本/传感器等模态记录 | 见下 |
| `validation` | 必填与坐标范围校验 | 见下 |
| `output` | 输出形状 | `{"mode":"standard","drop_empty":true,"include_report":true,"include_raw_attributes":true,"summary":true}` |

## 角色（fields 的键）

`id, x, y, z, time, value, type, image, video, text`

嵌套 JSON 用点路径，例如 `location.lng`、`metrics.risk`。引擎会自动展平嵌套字段，但工具场景建议显式写出。

## filters 操作符

`eq, ne, gt, gte, lt, lte, in, not_in, exists, missing`

## validation

```json
{
  "required": ["x", "y"],
  "missing_policy": "invalid",
  "coordinate_range": "auto",
  "allow_invalid": true
}
```

- `missing_policy`：`invalid` | `drop` | `default` | `keep`
- `coordinate_range`：`auto` | `lnglat` | `cartesian`

## crs（真实坐标投影）

```json
{ "crs": { "source": "EPSG:4326", "target": "EPSG:3857", "always_xy": true } }
```

- `source` 可省略，默认取 ingest 的 `coordinate_system`。
- 只有设置 `target` 才会调用 `pyproj` 做坐标变换；未安装 pyproj、缺少源 CRS、非法 CRS 都会明确报错（不会悄悄跳过）。
- 只变换水平坐标 (x, y)，保留 z；`always_xy=true` 按 (lon, lat) 顺序解释 EPSG:4326。
- 变换后 `geometry.spatial_ref` 变为 target，bbox/dataset bounds 重新计算，报告新增 `crs_transformed` 事件。
- 如果未设置 `crs.target`，`coordinate_system` 只是标签，不做任何变换。

## modality_bindings

```json
[{
  "source": "examples/sample_modalities.csv",
  "method": "id",
  "object_id_field": "id",
  "modality_id_field": "object_id",
  "modality_type_field": "modality",
  "uri_field": "uri",
  "content_field": "content",
  "time_field": "time"
}]
```

- `method`: `id` 或 `nearest`（nearest 需 `x_field`/`y_field`，可选 `max_distance`，距离按原始坐标单位）。
- `source` 若是相对路径，相对当前工作目录解析；在规则里请写绝对路径或保证 cwd 正确。

## 输出模式

`compact | standard | full | debug`。`compact` 省去 `source` 等溯源字段，但保留 `modality` 与 `semantic`（v0.8.0 起）。`debug` 额外附加 `debug` 字段。

## 红线

- 所有默认值、单位换算、过滤、属性裁剪都必须由用户确认或在原始请求中明确给出。
- 不要依赖模型"猜"字段；先用 `plan` 的 `evidence` 和 `confidence` 向用户确认低置信度项。
- 修改规则后重新 `apply` + `validate`，不要手改导出文件。
