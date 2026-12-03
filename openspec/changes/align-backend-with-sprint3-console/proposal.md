## Why

Sprint 3 前端（PR #88）已经按「数据集模型」这一作用域展示预测与风险数据，并把公开数据集样本
预览、全局训练的多仓库来源与超参做进了界面；后端有几处没有同步，导致：

1. 用公开数据集训练的模型在预测/风险列表/趋势里被标成 `global`（前端显示「全局模型」）；
2. `GET /datasets/{id}/samples` 只返回哈希与标签，样本预览页的提交时间与 14 维特征全显示「—」
   （数据库里其实已经存了 `committed_at` / `features`，迁移 0022 写入）；
3. `POST /models/global` 不接收 `repository_ids` / `hyperparams`，前端多仓库来源与超参设置被静默忽略。

## What Changes

- 预测与风险审查的模型作用域改用统一的 `scope_of()` 判定：仓库模型 `repo`、其他仓库模型 `cross`、
  `repository_id` 为空但 `config.scope=dataset`（或历史 `dataset_id`）为 `dataset`、其余为 `global`
- `GET /datasets/{id}/samples` 返回 `committed_at` 与 `features`（有则返回，无则 `null`）
- `POST /models/global` 接收 `repository_ids`（限定参与训练的仓库）与 `hyperparams`（各算法超参），
  并把实际使用的仓库范围记录到模型 `config` 便于追溯

## Capabilities

### New Capabilities

- `model-scope-consistency`：模型作用域在预测、风险列表、趋势、导出中口径一致
- `dataset-sample-preview`：公开数据集样本预览包含提交时间与 14 维特征
- `global-training-scope`：全局训练支持指定仓库范围与超参

### Modified Capabilities

- 无

## Impact

- 接口：`POST /predictions/run`、`GET /repositories/{id}/predictions` 等返回的 `model_scope` 新增
  `dataset` 取值（只影响数据集模型，历史仓库/全局模型返回值不变）；
  `GET /datasets/{id}/samples` 增加两个字段；`POST /models/global` 新增两个可选参数。
- 数据：无数据库迁移；`features` / `committed_at` 复用 0022 已有列。
- 测试：补充数据集作用域、样本字段、全局训练参数三组用例。
