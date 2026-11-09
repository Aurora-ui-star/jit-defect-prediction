## Why

《项目要求》图 3⑦「预测结果解释」要求「**选择不同 XAI 技术**，展示解释结果」，而现状有三个问题：

1. 归因结果**实际为空**：详情页读出 0 条风险因素，`_ensure_attribution` 用 `except Exception: return` 把真实原因全部吞掉，排查时无从下手；
2. 即使算出来也**不可读**：782 维里绝大多数是语义向量，按贡献度排序后前几名是 `s583` 这类无业务含义的列名；
3. **只有一种解释方式**：接口没有 `method` 参数，用户无法换一种 XAI 视角交叉验证。

本变更把归因链路从「算不出来 / 看不懂 / 没得选」修到「算得出、只看 14 维专家特征、可在 SHAP 与 LIME 之间切换」。

## What Changes

- 修复按需归因：异常不再被静默吞掉，改为记录告警日志（含堆栈）；修掉「语义向量为空就提前返回」的硬伤，使 Kamei14（纯 14 维）模型也能产出归因。
- 归因结果只展示 14 个 Kamei 专家特征；768 维语义向量合并为一项「语义特征（768 维合计）」。库内旧缓存若仍是逐维语义列名，读取时识别并重算。
- 新增第二种 XAI 方法 **LIME**（局部加权线性代理），与 SHAP 返回**完全一致的结构**；`GET /commits/{commit_hash}` 新增 `method` 查询参数，取值 `shap`（默认）或 `lime`。
- 归因缓存按方法分别保存（`prediction.attributions`），互不覆盖；`top_factors` 继续保存默认方法的归因结果，保持既有读取方（修复建议）不受影响。
- 前端提交详情页增加 XAI 方法切换控件，切换后按所选方法重新请求并展示。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `prediction-explanation`：修订「风险因素归因」需求（限定暴露的维度 + 按需计算与失败可见），新增「可切换的 XAI 归因方法」需求

## Impact

- 后端：`app/offline/explain.py` 增加 LIME 路径与统一入口；`app/api/v1/endpoints/predictions.py` 增加 `method` 参数与按方法缓存；`app/models/prediction.py` 增加 `attributions` 列 + 一条 alembic 迁移。
- 前端：`api/commits.ts` 的 `fetchCommitDetail` 增加 `method` 参数；`CommitDetailPage` 增加方法切换。
- 接口：API-04 增加**可选**查询参数，响应字段不变，接口数量不变，故《产品设计文档》接口清单无需改动。
- 依赖：**不新增**。`lime` 不是必需依赖，LIME 按原始定义用既有 `numpy` 实现（扰动采样 + 指数核 + 加权岭回归）。
- 数据：历史预测的 `top_factors` 若含逐维语义列名，会在下次查看详情时按新口径重算并覆盖，不会出现新旧格式混合。
