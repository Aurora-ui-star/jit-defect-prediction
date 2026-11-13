## Context

见 `proposal.md`。现状中的三个数据源：

| 页面 | 现在的取模型方式 | 代码位置 |
| --- | --- | --- |
| 风险列表 / 提交详情 | 本仓库 AUC 最优且有预测的模型（按名字或 `repository_id` 过滤）→ 全局兜底 | `backend/app/services/prediction.py:61-89` |
| 趋势 | `ModelRunRepo.get_active()`（全系统唯一的 `is_active`） | `backend/app/services/trend.py:99-117` |
| 模块分布 | 同上 | `backend/app/services/module_distribution.py:48-61` |
| CSV 导出 | 同上 | `backend/app/services/risk_export.py:48-69` |
| 仓库详情高风险数 | 列表口径 | `backend/app/api/v1/endpoints/repositories.py:138-170` |

`ModelRun.is_active` 是单值语义（「同一时刻只有一个生效模型」），全局训练用 `update(ModelRun).values(is_active=False)` 清空全表，于是仓库模型失去生效标记，趋势/分布/导出随之换模型，而风险列表仍按仓库挑模型——这是矛盾 2 的根因。矛盾 1 的根因是列表侧的多余过滤：`ModelRun.repository_id == repository_id OR ModelRun.name LIKE '%-{id}-%'` 把跨仓库模型排除了。

## Goals / Non-Goals

**Goals**

- 一个函数决定「这个仓库现在用哪个模型」，五个数据入口都依赖它。
- 跨仓库预测可见且来源可标注。
- 全局训练不再破坏仓库级生效状态。

**Non-Goals**

- 不引入「每个仓库各自一个 active 模型」的新表结构（改动过大，且 `is_active` 已被模型管理页的切换按钮使用）。
- 不改预测写入路径与模型产物的存储格式。
- 不改模型管理页「设为生效」的交互。

## Decisions

### 决策 1：新增 `resolve_review_model(session, repository_id) -> ResolvedModel`

返回 `(model_run, scope)`，`scope ∈ {repo, cross, global}`。优先级：

1. `repository_id == 本仓库 AND is_active AND 该模型有本仓库的预测行` → `repo`
   （用户显式激活的模型优先，且必须真的有预测，否则列表会空）。
2. 本仓库自己训练、且在本仓库产出过预测的模型里，`auc` 降序取第一条 → `repo`
   （换下的旧模型也在此列：它的预测仍属于本仓库，不能因为换了模型就整页消失）。
3. 其他仓库训练、但在本仓库产出过预测的模型里，`auc` 降序取第一条 → `cross`
   （规则 1 的旧实现用 `ModelRun.name LIKE '%-{id}-%'` 过滤，把这类预测全排除了，这就是要修的 bug）。
4. 全局生效模型（`repository_id IS NULL AND is_active`）→ `global`；查询结果可能为空，交给调用方抛 `PREDICTION_NOT_READY`。

规则 2/3 都把「已产出本仓库预测」作为前提：刚重训、还没跑预测的模型不能拿来查列表，否则页面会空。

备选：只保留「本仓库 active → 全局」。否决——跨仓库预测永远不可见。
备选：按 `Prediction.predicted_at` 取最新一批。否决——重跑一次低质量模型会把列表整体换掉，用户难以预期；AUC 优先更稳定，且规则 1 已给用户显式覆盖的能力。

### 决策 2：`model_scope` 沿响应透出

- 风险列表 `RiskListPage.model_scope` 已存在，取值从 `repo/global` 扩为 `repo/cross/global`，并补 `model_source_repository_id`。
- 趋势、模块分布、导出响应各加 `model_run_id`（已有）+ `model_scope`。
- 前端在风险列表头部显示来源标签（`本仓库模型` / `跨仓库模型 · 仓库 #A` / `全局模型`）。

### 决策 3：全局训练只重置全局模型的生效状态

```python
session.execute(
    update(ModelRun).where(ModelRun.repository_id.is_(None)).values(is_active=False)
)
```

- 仓库级 `is_active` 继续由 `PUT /models/{id}/activate` 维护，仍是「每个仓库至多一个」。
- `global_model(session)` 的语义不变（只查生效的全局模型）。

### 决策 4：仓库详情的高风险计数走同一函数

`backend/app/api/v1/endpoints/repositories.py` 中两处 `count_by_risk_level(repo.id, RiskLevel.HIGH.value)` 改为先解析模型再带 `model_run_id` 计数，避免「列表与仓库卡片数字不一致」。

## Risks / Trade-offs

- [规则 2 选出的模型可能没有完整覆盖该仓库的全部提交] → 这是既有行为的延续（列表本来就只展示有预测的提交）；响应里的 `model_run_id` 让用户能看出当前批次。
- [每次请求多一到两次查询] → 三条都是走索引的小查询；已有性能测试的 P95 预算 2000ms，余量充足。
- [模型被删除后预测行级联删除，导致规则 2 落空] → 自动落到规则 1 或 3；列表抛出 `PREDICTION_NOT_READY` 而不是 500。
- [前端演示数据仍带三档等级] → 演示模式独立于真实接口，本次只保证真实链路一致，演示数据在阈值改造中同步处理。
