# GeoDatasSkills DSH workflow 模板

本目录提供可直接用于 DSH `workflow` 工具的编排模板，用于把多源批处理里 `needs_review` 的源扇出给多个 subagent 做只读复核。**只读复核；不执行 apply，不修改文件。**

## 文件

| 文件 | 用途 |
|---|---|
| `geodata-batch-review.workflow.js` | `workflow` 工具的 `script` 正文。按 `args.sources` 分波（每波 ≤8 个）调用子 agent，返回结构化复核结果与聚合问题 |
| `build-args-from-batch.mjs` | 从 `batch_report.json` 生成 `args`：默认只选 `needs_review` 源，`--all` 选全部 |
| `test/run.mjs` | 纯 Node 语法 + 行为模拟测试：并发分波、null 子结果、空参数报错 |
| `example-call.json` | 调用 `workflow` 工具的参数形状示例（script 以文件内容填入） |

## 使用流程

1. 先用 `geodata_batch` 工具（或 `python -m geodataskills batch <清单|目录> --out-dir <out>`）生成预检报告。
2. 生成 workflow 参数：

   ```bash
   node dsh/workflows/build-args-from-batch.mjs outputs/dsh-review-demo/batch_report.json \
     --out outputs/dsh-review-demo/workflow-args.json
   ```

3. 在一个支持 `workflow` 工具的 DSH 会话（例如 `geodata` preset）里调用 `workflow`：
   - `meta`: `{ "name": "geodata-batch-review", "description": "只读复核 GeoDatasSkills 批次中的待确认源", "phases": [{ "title": "source review", "detail": "每源一个子 agent 复核 plan 并返回问题" }] }`
   - `script`: `dsh/workflows/geodata-batch-review.workflow.js` 的**文件内容**（不含 `export const meta`；脚本以顶层 `return` 结尾）
   - `args`: 上一步生成的 JSON（`{ batchId, sources: [{ id, source, plan, needsConfirmation, warnings }] }`；可选 `concurrency`，默认 8，最大 8）
4. 读取返回的 `aggregatedQuestions` 向用户一次性确认。确认后按 `skill/geodata-ingest/references/batch.md` 的流程：写入确认后的规则 → `geodata_apply` → `geodata_validate`（或对无待确认项的清单用 `batch --apply`）。

## 脚本约定（与 DSH workflow 引擎一致）

- 纯 JavaScript 脚本体；顶层 `await`；以 `return <JSON value>` 结尾。**不要用 Node 直接运行 `.workflow.js`**（它不是模块，没有 import/export）。用 `node dsh/workflows/test/run.mjs` 验证。
- 可用钩子：`agent(prompt, { label, phase, schema })`、`parallel(thunks)`、`pipeline(...)`、`phase(title)`、`log(message)`；`args` 是传入的普通 JSON。
- 结构化结果 schema 仅用 DSH 支持的子集（`type`/`properties`/`required`/`additionalProperties`/`items`/`enum`/`const`/`oneOf`）。脚本不访问文件系统；所有读取由子 agent 完成。
- 子 agent 失败时 `agent()` 返回 `null`，本模板把它记录为该源 `ok:false`，不会让整个批次静默丢失。
- 默认每波最多 8 个源；更大的批次自动分波执行。

## 示例调用参数（`example-call.json`）

```json
{
  "meta": {
    "name": "geodata-batch-review",
    "description": "只读复核 GeoDatasSkills 批次中的待确认源",
    "phases": [{ "title": "source review", "detail": "每源一个子 agent 复核 plan 并返回问题" }]
  },
  "script": "<contents of dsh/workflows/geodata-batch-review.workflow.js>",
  "args": {
    "batchId": "sample-batch",
    "concurrency": 8,
    "sources": [
      {
        "id": "sample_points",
        "source": "C:/path/to/GeoDatasSkills/examples/sample_points.csv",
        "plan": "C:/path/to/GeoDatasSkills/outputs/dsh-review-demo/sample_points/plan.json",
        "needsConfirmation": ["crs"]
      }
    ]
  }
}
```

> `workflow` 工具仅在用户明确要求 workflow / 大规模多 agent 编排时使用；一两个源的复核直接用普通 subagent 即可（见 `skill/geodata-ingest/references/batch.md`）。

## 验证

```bash
node dsh/workflows/test/run.mjs
node dsh/workflows/build-args-from-batch.mjs outputs/dsh-review-demo/batch_report.json | head
```
