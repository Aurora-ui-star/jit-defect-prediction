# design

## Context
- 仓库批次训练 `backend/app/services/training_batches.py:419-457` 已是标准实现：只写 `test_scores` 与 `evaluated_at=None`，训练后用 `register_default_model` 兜底默认模型。
- 规范 `openspec/specs/model-training/spec.md` 的「评估由用户显式触发」「最优模型登记与生效」「尚未评估的模型」要求训练不写指标、不登记生效，评估才落指标并登记。
- 本次复核确认的偏差：`offline/pipeline.py` 的 `_training`、`services/global_model.py`、`services/dataset_model.py` 仍写指标和 `evaluated_at`；`global_model` 清 `is_active` 时未限定作用域；`services/model_metrics.py` 不判断是否已评估且不含 MCC；`model_evaluation.py` 写 MCC 用固定 0.5；`model_metrics.threshold_for_run` 对全局/数据集返回默认值而非账号阈值；`pipeline._predicting` 按 `auc is not None` 挑仓库模型。

## Decisions
### 决策 1：三条训练路径统一为「只存打分，不落指标」
- 三处都写 `run.test_scores = {"labels": [...], "scores": [...], "effort": [...]}`（`effort` 保持 float 列表，便于 `recall_at_effort`/`popt`），不写 `auc/f1/precision/mcc/recall_at_20pct_loc/popt`（保持 NULL），`evaluated_at = None`。
- 归一化区间仍写 `config["normalization"]`，其余 config 保持。
- 原因：与规范「训练阶段只产出模型并留存测试集打分」一致；避免用户看到未经确认的指标。

### 决策 2：默认生效模型只兜底、不比较、不跨作用域
- 三条路径改用 `register_default_model(session, [done runs])`：若该作用域（仓库 / 全局）已有生效模型则不动；没有则取本次完成模型中 id 最小者设为生效（`register_default_model` 既有规则，结果确定可复现）；dataset 作用域不自动登记（与 `register_default_model` 现有规则一致，交由评估登记）。
- 全局模型训练必须用 `ModelRunRepo.activate`（作用域感知），或在 `register_default_model` 内完成，禁止全表 `update(is_active=False)`。
- 原因：`resource-cleanup` 的「生效模型只用于预测页默认选中与无预测时兜底」，与 `model-training`「训练不登记生效、评估后才按 AUC 替换」兼容：默认只是没有生效者时的临时项，评估完成后按 AUC 参与比较。

### 决策 3：读时指标看 `evaluated_at`，MCC 也按当前阈值重算
- `metrics_for_run`：`run.evaluated_at is None` 直接返回 `{f1: None, precision: None, recall: None, mcc: None, threshold: None}`；否则用 `test_scores` 按 `threshold_for_run` 计算 `effort_unaware_metrics` 的 f1/precision/recall/mcc。
- `_model_payload` 的 `computed` 覆盖 `values["mcc"]`；`evaluate_model` 落库 MCC 改为 `unaware.mcc`（与 F1/Precision/Recall 同一阈值），删除固定 0.5 的 `DEFAULT_THRESHOLD` 特例。
- 原因：规范要求「未评估的模型评估指标为空」与「用户发起评估 → 按该仓库当前缺陷阈值计算各项指标并落库」；MCC 是阈值相关指标，固定 0.5 与「各项指标按当前阈值」矛盾。

### 决策 4：全局 / 数据集模型的评估阈值取账号当前阈值
- `threshold_for_run`：`repository_id` 存在时取该仓库 `defect_threshold`（回退 0.5）；为 `None`（全局/数据集）时用 `thresholds.current_threshold(session, run.owner_id)`（该账号任一已保存阈值，回退 0.5）。
- 原因：缺陷阈值已经是账号级操作（`apply_global_threshold`），全局与数据集模型的评估口径必须与账号设定一致。

### 决策 5：离线预测选模型顺序
- `pipeline._predicting`：`context.active_local` → `ModelRunRepo.get_active_for_repository(repo.id)` → 最近 `DONE` 且 `deleted_at is None` 的本仓库模型（`trained_at desc, id desc`）→ `global_model(session)`。
- 不改 `resolve_review_model`（风险列表展示跟随最近预测），避免扩散。
- 原因：训练完成未评估时 `auc` 为 NULL，旧过滤会跳过刚登记默认的模型，错误回退到全局模型。

### 决策 6：规范更新方式
- `model-training/spec.md` 用 MODIFIED 更新「多类模型训练」与「评估由用户显式触发」；`global-model/spec.md` 用 MODIFIED 更新「全局模型训练」；`resource-cleanup/spec.md` 用 REMOVED 「生效模型由训练自动维护」 + ADDED 「生效模型由评估维护」。
- 理由：后两者的旧文案直接与新语义冲突，保留旧名会造成归档后规范自相矛盾。

## Risks
- 已有测试依赖「训练后 auc 非空 / evaluated_at 非空」，需同步改为「训练后为空 + 已有 test_scores + 默认生效模型存在」，并新增评估后的生效与指标测试。
- 历史模型（`evaluated_at` 为迁移回填的训练时间且指标存值）读时仍按当前阈值重算，不破坏旧展示。
- 前端评估页已有「未评估 → 显示 未评估」逻辑，接口返回 NULL 不会引发渲染异常；需回归前端单测。
