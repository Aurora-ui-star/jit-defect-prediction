## Why

风险列表当前只有「缺陷概率降序」和「提交时间降序」两种排序。实测 4 个仓库 × 3 种时间切分的结果显示：

- 经典模型的 AUC 在 0.70~0.77，排序能力正常；
- 但 effort-aware 指标系统性低于随机基线：随机森林 Popt 均值 0.358（随机线 0.5）、Recall@20%LOC 0.138（随机线 0.20），75% 的切分里 Popt 低于随机。

根因不是模型不会排序，而是**目标错配**：模型学到「改动越大越可能有缺陷」，把大提交排在前面；而 effort-aware 指标衡量的是「每审查一行代码能抓到多少缺陷」，大提交的单位工作量缺陷密度反而低。诊断中模型分数与改动量相关性 0.633，按改动量升序排列的 Popt 高达 0.839。

本变更提供一种**可选的审查预算排序**，让用户在「按概率」和「按每行风险」之间切换，不改训练、不改存储。

## What Changes

- `GET /repositories/{id}/predictions` 与 `GET /repositories/{id}/predictions/export` 的 `sort` 增加取值 `effort_aware`；
- 该模式下按 `risk_probability / sqrt(LA + LD + 1)` 降序排列（LA/LD 取该模型特征集对应向量的 `f5_la`/`f6_ld`）；
- 默认排序保持 `risk_desc`，既有页面行为不变；
- 前端风险列表的「排序方式」增加「审查效率降序」，并写入 URL 状态（返回列表时保持）；
- 导出与列表使用同一排序口径。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `web-console`：风险列表排序增加「审查效率（effort-aware）」口径

## Impact

- 后端：`repositories/prediction.py` 增加 effort 排序表达式；`services/prediction.py`、`services/risk_export.py` 透传特征集与排序；接口枚举扩展。
- 前端：`api/types.ts` 的 `RiskSort`、`utils/riskList.ts` 选项、URL 状态解析。
- 数据：不新增表、不新增迁移；只读取 `feature_vector.f5_la`/`f6_ld`。
- 指标口径：effort_aware 是排序口径，不改变存储的概率；该模式下 AUC 不再适用，页面需提示用户看 Popt / Recall@20%LOC。
- 依赖：不新增。
