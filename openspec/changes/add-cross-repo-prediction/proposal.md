## Why

图 3⑤ 要求「选择待预测数据集进行预测」。现在只能看「分析仓库时顺带产生的预测」，
无法用 A 仓库训练的模型去预测 B 仓库，接口也不会标注模型来源。

## What Changes

- 新增 `POST /predictions/run`，请求体 `model_run_id` + `repository_id`（任意仓库）；
- 复用模型产物批量推理，预测结果写入 `prediction` 表；
- 响应标注模型来源：`model_scope`（`repo` / `cross` / `global`）与 `model_source_repository_id`；
- 校验特征集匹配：模型用 782 维就不能喂 14 维数据，返回 `FEATURE_SET_MISMATCH`；
- 模型产物不存在返回 `PREDICTION_NOT_READY`。

## Capabilities

### New Capabilities

- `cross-repo-prediction`：用任意模型预测任意仓库并标注来源

### Modified Capabilities

- 无

## Impact

- 接口：新增 1 个写接口；错误码 +1。
- 数据：复用 `prediction` 表，按 `(commit_id, model_run_id)` 幂等写入。
- 前端：预测页可选模型与目标仓库并展示来源。
