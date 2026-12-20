# 免费多源数据接入体检 · 网页入口

`index.html` 是 GeoDatasSkills 的“免费多源数据接入体检”落地页。页面上传一个文本样例后，调用真实 `inspect_source` + `plan_rules`，即时返回字段画像、候选角色映射（证据 + 置信度）、质量警告、待确认问题与可下载的 `draft_rules.json`。

## 启动

```bash
python tools/healthcheck_server.py --port 8788
# 打开 http://127.0.0.1:8788/
```

- 依赖：Python 3.10+（只用标准库 + 本仓库 `src/geodataskills`）
- 默认绑定 `127.0.0.1`，仅本机可访问；文件写入临时目录，请求结束即删除；不会发到云端
- 上传上限 2 MB；支持 CSV / TSV / JSON / GeoJSON / WKT / GPX / KML / TXT 文本样例
- GeoPackage / GeoTIFF / LAS·LAZ / Shapefile 等二进制格式不在此网页上传范围（页面会提示走人工体检通道）
- 示例数据：`sample_points.csv`、`sample_gaps.csv`、`sample_geojson.json`、`sample_places.kml`（全部为仓库内合成样例）

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 落地页 |
| GET | `/api/health` | 健康检查 |
| GET | `/api/sample?name=sample_points.csv` | 读取合成样例 |
| POST | `/api/healthcheck?filename=xxx.csv` | 请求体为文件字节；返回 `{ok, filename, source_type, inspection, plan}` |
| GET | `/assets/...` | 演示截图 / 教程视频 / GIF（来自 `docs/assets`） |

`/api/healthcheck` 返回的 `inspection` 包含 `record_count`、`schema_fields`（前 80 字段）、`inferred_mapping`、`mapping_evidence`、`warnings`、`sample_rows`；`plan` 包含 `draft_rules`、`field_plan`、`needs_confirmation`、`warnings`、`assumptions`。

## 适合哪些场景

- 数字孪生 / 智慧城市 / Web3D 集成商：项目启动前对陌生数据做“接入体检”
- GIS / 数据治理团队：快速了解字段、缺失、坐标系和待确认项
- 售前 / 咨询：把“数据接入评估”做成可重复、可展示的标准动作

## 改动指引

- 客户联系方式在 `index.html` 的 “隐私与边界” 段落（当前链到 GitHub Issue）；换成你的对接邮箱/微信时保留“只接受合成或脱敏样例”的提示
- 若要公网部署：需额外加鉴权、访问限流、CSRF/跨域策略、上传内容隔离；当前版本只面向本地演示/内网入口
- 自动初检结果是启发式，不是数据质量认证；不要删掉这条边界说明
