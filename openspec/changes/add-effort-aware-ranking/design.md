## Context

风险列表的排序口径目前写死在 `PredictionRepo` 的 `_SORT_COLUMNS` 里，只有概率降序与时间降序。4 个真实仓库（httpx、requests、attrs、black）各 3 种时间切分的评估显示：模型 AUC 0.70~0.77，但 Popt 均值 0.358~0.482、Recall@20%LOC 0.138~0.256，多数切分低于随机基线。

诊断结论：模型分数与改动行数强相关（r=0.633），而 effort-aware 最优排序按「缺陷数 / 改动行数」的密度排序；直接按概率排会把大提交排在最前，单位工作量收益低。

## Decisions

### D1：采用 `p / sqrt(LA + LD + 1)`，而不是纯 `p / (effort + 1)`

30 次训练/评估的对比：

| 排序 | Popt | Recall@20%LOC | AUC |
|---|---|---|---|
| 原始概率 | 0.406 | 0.164 | 0.743 |
| `p / (e + 1)` | 0.731 | 0.504 | 0.493 |
| `p / sqrt(e + 1)` | 0.659 | 0.426 | 0.602 |
| `p / log(e + 1)` | 0.538 | 0.304 | 0.678 |

纯线性折算把 effort-aware 指标拉得最高，但 AUC 掉到随机水平，等于放弃概率排序；`sqrt` 在 Popt（0.66）、Recall@20%（0.43）与 AUC（0.60）之间平衡最好，作为默认可选模式。

### D2：只改排序，不改训练与存储

模型仍输出概率，`prediction` 表不新增字段。effort_aware 是读时排序，切换模式不需要重新预测或迁移，失败面最小；训练侧的 effort-aware 目标（如 EALR）留作后续迭代。

### D3：effort 取模型对应特征集的 `f5_la + f6_ld`

`feature_vector` 可能同时存在 `kamei14` 与 `kamei14+semantic` 两行。排序时按 `model_run.feature_set` 过滤，避免 join 出重复行；没有对应向量时 `COALESCE` 为 0，分母退化为 1，等价于按概率排序，不丢行。

### D4：列表与导出共用同一口径

导出必须与页面看到的顺序一致，因此 `list_all_by_repository` 复用同一个排序表达式，不单独实现。

### D5：默认排序不变

`risk_desc` 仍是默认值，既有链接、书签与页面行为不变；effort_aware 需要用户显式选择。

## Risks

- **AUC 下降**：该模式本来就是用概率排序换审查效率，页面需提示「该口径看 Popt / Recall@20%LOC，不看 AUC」。
- **大提交被系统性后置**：可能漏掉少量「改动大且确实高密度」的提交；保留概率排序作为默认可缓解。
- **跨数据库表达式**：MySQL 8 与 SQLite（单测）均支持 `sqrt`，已在两种方言验证。
- **排序稳定性**：仍保留 `(committed_at, prediction.id)` 兜底，分页不跳条。
