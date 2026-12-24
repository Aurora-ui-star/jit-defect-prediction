# fix-training-evaluation-consistency

## Why
`model-training` 规范已把「评估」拆成用户显式动作（训练只留存测试集打分，不写指标、不登记生效模型）。但业务逻辑复核发现只有仓库批次训练跟上了：离线管线、全局模型、公开数据集三条路径仍在训练时写入 AUC / F1 / Precision / MCC / Popt / Recall@20%LOC 与 `evaluated_at`，全局模型训练还会清掉数据集模型的 `is_active`；读时指标在未评估模型上返回按旧存值计算的 F1 / Precision / Recall；MCC 在评估时固定按 0.5 存却对外宣称按当前阈值重算；全局/数据集模型的阈值取的是默认值而非账号阈值；离线预测在仓库模型「训练完成但未评估」时会跳过它回退全局模型。这些与 `model-training`、`global-model`、`resource-cleanup` 规范不一致，用户要求按业务逻辑修复并复查。

## What Changes
- 离线管线、全局模型、公开数据集三条训练路径对齐仓库批次：训练阶段只留存 `test_scores`（含 effort），`evaluated_at` 置空，指标列保持为空；不再在训练时计算指标。
- 三条路径改用「默认生效模型」语义：仅当该作用域尚无生效模型时，从本次完成模型中按 id 最小确定一个默认（不比较 AUC、不碰其它作用域；数据集作用域不自动登记）；全局模型训练不再清空数据集/仓库模型的 `is_active`。评估完成后仍按 AUC 登记最优生效模型。
- 读时指标 `metrics_for_run`：未评估（`evaluated_at` 为空）时返回空的 F1/Precision/Recall/MCC 与 `threshold=null`；已评估时按当前阈值重算四项（含 MCC）；`evaluate_model` 落库的 MCC 也改按当前阈值计算。
- `threshold_for_run`：仓库模型取仓库阈值；全局/数据集模型取所属账号当前阈值（`current_threshold`），无账号阈值时回退全局默认 0.5。
- 离线预测的模型选择：本仓库生效模型 → 本仓库最近完成（未评估也可）模型 → 全局模型，避免刚训练但未评估的模型被跳过。
- 同步规范：`model-training` 的多类模型训练场景与评估触发场景补充所有训练入口一致；`global-model` 训练不再自动切换生效模型；`resource-cleanup` 「生效模型由训练自动维护」改为「生效模型由评估维护」。

## Capabilities
### Modified Capabilities
- model-training: 明确三条训练入口都不在训练阶段写指标；统一未评估指标为空的语义。
- global-model: 全局模型训练不再自动把最优模型设为生效，改为仅在尚无生效全局模型时登记默认模型。
- resource-cleanup: 生效模型维护由「训练后按 AUC 自动维护」改为「评估后按 AUC 维护，训练仅在无生效模型时给默认」。

## Impact
- 后端：`backend/app/offline/pipeline.py`、`backend/app/services/global_model.py`、`backend/app/services/dataset_model.py`、`backend/app/services/model_metrics.py`、`backend/app/services/model_evaluation.py`、`backend/app/api/v1/endpoints/models.py`。
- 测试：`backend/tests/test_api_global_model.py`、`backend/tests/test_offline_pipeline_training.py`、`backend/tests/test_model_metrics.py`、`backend/tests/test_api_models.py` 及新增用例。
- 无数据库迁移；前端展示已按 `evaluated_at` 区分未评估，无需改动。
