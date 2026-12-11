## Context

- `app/api/v1/endpoints/predictions.py` 的 `_compute_attribution` 直接调用
  `explain()`；`explain.py` 的 SHAP KernelExplainer 只传 `rows`，不传 `history`；
- 序列模型 `predict_proba(features, history=None)` 在 `steps > 0` 时代码会访问
  `history`，导致 `AttributeError`；
- `app/services/training_batches.py` 的 `_run_batch` 是线程模式入口，
  与 worker 的 `run_pending_once` 不同，它没有结清 `training_job`。

## Decisions

### D1：先明确降级，而不是补 history

补 history 需要为每条背景样本构造前 K 个提交的序列，且 SHAP 合成样本的历史
本就不成立；课程阶段先按 Issue 建议方案 A 明确「该模型不支持归因」，
避免异常栈和误导性空数据。完整方案留待后续变更。

### D2：线程模式与队列模式共用 finish_job

`_run_batch` 在 `_execute` 后统一 `finish_job(ok/error)`，与 worker 路径一致；
即使 `_execute` 抛异常也结清，防止僵尸 PENDING 永久占配额。

## Risks

- 序列模型仍然没有归因（产品能力限制），但至少语义明确、无异常；
- `finish_job` 会覆盖任务状态，需保证 `_execute` 已自行落库的模型状态不被回滚；
  当前 `_execute` 失败时先 `session.rollback()` 再结清任务。
