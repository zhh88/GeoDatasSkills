# 参与贡献 GeoDatasSkills

感谢你愿意参与。GeoDatasSkills 是一个开源内核 + 商业增值层的项目，贡献流程需要同时保护社区与你本人的权益。

## 开始之前

- 小改动直接提 PR；较大的功能、模型字段变更、协议变更请先开 Issue 讨论，避免重复劳动。
- **不要在 Issue、PR、测试或示例里放任何真实客户数据、密钥、Token、内部地址或受保密约束的规则**。示例和 fixture 只接受合成数据。
- 不接受隐藏遥测、后门或许可证规避代码。
- 提交代码即表示你同意本仓库的 [CLA.md](CLA.md)（个人贡献者许可协议），并在每个 commit 上做 DCO 签名（`git commit -s`）。

## 许可与版权头

- 社区内核使用 MIT（见 [LICENSE](LICENSE)）。
- 每个新增的 `.py` 文件第一行应为：
  ```python
  # SPDX-License-Identifier: MIT
  ```
- 商业组件、行业规则包、私有评测集**不要**提交到本仓库，见 [docs/OPEN-CORE.md](docs/OPEN-CORE.md)。
- 不要从其他项目拷贝不兼容许可的代码。引入第三方代码前先开 Issue 说明来源与许可。

## 开发环境

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests -p "test*.py" -v
```

未安装为可编辑包时可临时设置 `PYTHONPATH=src`（PowerShell：`$env:PYTHONPATH='src'`）。

## 质量要求

- 修 bug 必须带回归测试；新增规则能力必须带 golden 用例（见 `evals/`）。
- 保持**零强制运行时依赖**；重依赖只能作为 optional extra，并保证缺失时优雅降级。
- 修改 `UnifiedDataSet` / `RuleProfile` 的字段或语义时，必须同步更新 `src/geodataskills/schemas/` 下的 JSON Schema 与 `schema_version` / 变更说明；破坏性变更需要新增主版本 schema，不能静默改语义。
- 不改变现有输入在默认规则下的确定行为，除非在 PR 中明确说明并更新 golden 期望。
- 新能力必须如实写入 README，区分“深度支持 / 元数据识别 / 仅登记”。

## Commit 与 DCO

```
feat: add reproducible ingest manifest
fix: keep modality in compact output

Signed-off-by: Your Name <you@example.com>
```

`-s` 添加的 `Signed-off-by` 表示你确认有权提交该贡献，并同意 [DCO](https://developercertificate.org/) 的条款。

## 外部贡献与 CLA

首次提交代码前，请通过仓库 Issue 联系维护者完成 [CLA.md](CLA.md) 签署（个人或所在单位）。CLA 只授予项目方使用、再许可与重新分发的权利，你保留自己贡献的著作权。未完成的 CLA 的代码 PR 暂不合并。

## 安全与敏感问题

发现安全漏洞请不要公开细节，先通过仓库维护者公开的联系渠道私下报告，修复后再公开。
