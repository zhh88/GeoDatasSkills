# GeoDatasSkills DSH Skill

`geodata-ingest/SKILL.md` 是 GeoDatasSkills 在 DeepSeek Harness（DSH）中的 Agent 编排入口：把“读未知数据 → 提映射 → 问确认 → 执行 → 校验 → 汇报”的标准流程交给 Agent，真正转换由确定性引擎完成。

## 文件

```
geodata-ingest/
  SKILL.md                   # 主 Skill：流程、命令、红线
  references/
    workflow.md              # 确认门控、失败处理、批处理、汇报模板
    rules.md                 # RuleProfile 速查
    output.md                # job 产物、JSON Schema、manifest、validate
```

## 使用前准备

1. 在 GeoDatasSkills 仓库安装可编辑包（或在仓库内把 `src` 加入 `PYTHONPATH`）：

   ```bash
   python -m pip install -e .
   python -m geodataskills inspect examples/sample_points.csv --coordinate-system EPSG:4326 --pretty
   ```

2. 把本 Skill 安装到 DSH 的技能目录。方式一：使用 DSH 的 Skills 管理器导入 `skill/geodata-ingest`（若界面支持目录导入）。方式二：通过 `dsh_skills_upsert` 写入：
   - `name`: `geodata-ingest`
   - `description`: 取 `SKILL.md` frontmatter 的 description
   - `body`: `SKILL.md` 去掉 frontmatter 后的正文（references 目录建议一并放到技能目录）
   - `when_to_use`: “用户要接入、映射、转换或校验空间/多模态/时空数据时”

3. 在 DSH 新会话中直接描述任务，例如：

   > 把 `examples/sample_points.csv` 接入成统一时空对象模型，坐标是 EPSG:4326，风险值 ≥ 70 才保留。规则先给我看再执行。

   预期 Agent 行为：先 `inspect`/`plan` 并汇报置信度；在本例中坐标与字段都是高置信度，仍会把 CRS 作为假设说明；然后写入规则、`apply`、`validate`，最后给出产物路径与统计。

## 当前阶段（v0.10.0）

- **DSH Host 工具 bundle 已提供**：`dsh/geodata-bundle/`（已本地安装为本机 profile 的 `@local/geodata-skills-dsh`），提供 `geodata_inspect` / `geodata_plan` / `geodata_apply` / `geodata_validate` / `geodata_batch` 五个工具。安装方式与验收见 [dsh/geodata-bundle/README.md](../dsh/geodata-bundle/README.md)。
- **geodata Agent preset**（显示名 `GeoDatas analyst`）已在同一 bundle 中声明并激活，可在新会话的 preset 选择器中选择。
- **DSH workflow 模板**：`dsh/workflows/geodata-batch-review.workflow.js`（只读复核多源 plan、结构化问题、每波 ≤8 个 subagent、聚合问题）+ `build-args-from-batch.mjs`；说明见 [dsh/workflows/README.md](../dsh/workflows/README.md)。
- **多源 subagent 批处理**：`python -m geodataskills batch <清单|目录> --out-dir <out>`（默认只预检；`--apply` 只自动执行无 `needs_confirmation` 的源）或 `geodata_batch` 工具；操作协议与 subagent 提示词模板见 [geodata-ingest/references/batch.md](geodata-ingest/references/batch.md)。
- **深度适配器**：GeoPackage、KML/KMZ（无需额外依赖）、Shapefile（需 `pyshp`）、GeoTIFF（需 `rasterio`）、LAS/LAZ 点云（需 `laspy` + `lazrs`）。
- **真实 CRS 投影**：`rules.crs.target` + `pyproj`（`pip install -e ".[crs]"` 或 `[formats]`）；2D 水平变换，保留 z。
- 仍为 metadata-only：CityJSON / 3D Tiles / glTF。
- 安全边界：只本地执行；不上传数据；不手改导出数据；低置信度字段、CRS、单位、默认值必须向用户确认。

## 示例（可直接试跑）

```bash
# 1) 看数据画像与候选映射证据
python -m geodataskills inspect examples/sample_points.csv --coordinate-system EPSG:4326 --pretty

# 2) 生成规则草案（把输出的 draft_rules 保存成 rules.json，可按需修改）
python -m geodataskills plan examples/sample_points.csv --coordinate-system EPSG:4326

# 3) 写入 rules.json 后执行
python -m geodataskills apply examples/sample_points.csv --rules rules.json --out-dir outputs/demo --pretty

# 4) 校验结构 + manifest 哈希
python -m geodataskills validate outputs/demo/dataset.json --manifest outputs/demo/manifest.json --pretty
```
