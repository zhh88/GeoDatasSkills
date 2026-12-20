# 开放核心边界（Open-Core）

本文件明确 GeoDatasSkills 哪些资产留在 MIT 社区版，哪些属于商业层，以及贡献与发布的规则。

## 1. 社区内核（MIT，公开）

| 路径 | 内容 |
|---|---|
| `src/geodataskills/` | 统一时空对象模型、规则引擎、基础解析器、CLI、质量报告 |
| `src/geodataskills/schemas/` | 版本化的 UnifiedDataSet / RuleProfile / Manifest JSON Schema（对外协议） |
| `examples/` | 合成示例数据，不含任何客户数据 |
| `tests/` | 单元测试与回归测试 |
| `evals/` | 公开的 golden 用例（只使用合成数据） |
| `skill/` | DSH Skill 模板与工作流说明（用于引流与建立使用习惯） |
| `dsh/geodata-bundle/` | DSH Host 工具 bundle（inspect/plan/apply/validate/batch 的 Agent 工具层） |
| `src/geodataskills/adapters/` | 基础深度适配器：GeoPackage、GeoTIFF（rasterio 可选）、LAS/LAZ（laspy 可选）、Shapefile（pyshp 可选）、KML/KMZ（标准库） |
| `dsh/workflows/` | DSH workflow 模板（多源 subagent 复核）与参数生成脚本 |
| `src/geodataskills/crs.py` | 基于 pyproj 的真实 CRS 投影（可选依赖） |
| `docs/` | 公开文档、协议、许可边界、法律模板 |

社区版目标：让接入协议成为事实标准，降低开发者试用与集成成本。

## 2. 商业层（不随 MIT 仓库分发）

以下资产**不应**提交到公开仓库，应放在私有仓库或受商业许可约束的目录中，并加独立的许可证标识：

- 行业规则包（字段映射、单位换算、校验与修复规则、模态绑定规则）
- 高级/扩展专业格式适配器与商业增强（生产级性能优化、更多格式、企业 SLA 支持）。注意：v0.9.0 的 GeoPackage / GeoTIFF / LAS-LAZ 与 v0.10.0 的 Shapefile / KML-KMZ 基础深度适配器**已纳入 MIT 社区版**；商业层应聚焦其上的高级能力，而不是重复基础解析。
- 私有评测集、基准数据、失败样本库、质量基线
- DSH 规则工作台、批量编排、调度、审计、RBAC、工作流 UI
- 托管 API 与云服务
- 客户定制适配器、客户数据、交付 SOP
- SLA、培训、认证与咨询交付物

> 任何深度适配器只要放入公开仓库，就自动受 MIT 约束；决定开源前请先确认这符合商业策略。

## 3. 许可证标注规则

- 公开社区文件：`# SPDX-License-Identifier: MIT`。
- 商业文件：文件头标 `# SPDX-License-Identifier: LicenseRef-GeoDatasSkills-Commercial`（或未来选择的商业许可标识），并附商业许可链接；不要只靠口头约定。
- 不要在一个文件中混合两种许可。

## 4. 私有资产与提交卫生

- `.gitignore` 已预留 `private/`、`evals/private/`、`rules/private/`、`.env*`、`*.local` 等忽略项。
- 提交前检查：不含客户名称、真实坐标、联系方式、密钥、内部地址。
- 示例与公开评测集只用合成数据。
- 内部知识沉淀到受权限控制的私有仓库，而不是公开 Issue / PR。

## 5. 再许可与外部贡献

- 已经以 MIT 发布的版本不能追回，仍受 MIT 约束。
- 未来版本若要调整核心许可（例如改用 AGPL 或 BSL），必须拥有全部相关版权：因此外部代码贡献需先签 [CLA.md](../CLA.md)，允许项目方按任意条款再许可。
- 不接受会削弱上述再许可能力的贡献。

## 6. 决策记录

| 日期 | 版本 | 决定 |
|---|---|---|
| 2026-12-20 | v0.7.x 及之前 | 公开仓库代码按 MIT 分发（详见 `LICENSE`）。 |
| 2026-12-20 | v0.8.0 | 社区内核继续 MIT；明确上述商业层边界；新增 CLA、商标政策与法律模板；不改变已发布版本的许可。 |
| 2026-12-20 | v0.9.0 | 将 DSH Host 工具 bundle、多源批处理、GeoPackage/GeoTIFF/LAS-LAZ 基础深度适配器与真实 CRS 投影纳入 MIT 社区版；模型 schema 升至 1.1。 |
| 2026-12-20 | v0.10.0 | 将 Shapefile / KML-KMZ 基础深度适配器、DSH `geodata` preset 与 workflow 模板纳入 MIT 社区版。 |

## 7. 常见问题

**别人 fork 了怎么办？** 允许 fork，但不得使用官方品牌命名；官方版本、私有规则库、评测集与服务才是长期价值。

**公开 Skill 会不会被抄？** 会。Skill 用于建立使用习惯与标准；真正收费的是行业规则包、评测集、企业级能力与服务。

**可以把客户交付的适配器开源吗？** 只有客户书面同意且不含客户数据/秘密时才可考虑；默认放入商业层。
