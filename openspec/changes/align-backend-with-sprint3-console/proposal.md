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
- 新增 `POST /repositories/{id}/cancel`：取消排队中/运行中的分析任务，已入库提交保留；
  管线在每个阶段开始前检查取消状态，worker 返回 `CANCELED` 而不是 FAILED
- 新增 `POST /predictions/upload`：上传带 `commit_hash` 与 Kamei 14 维特征的 CSV，用指定模型打分，
  返回逐行概率与高风险统计（不写库）
- 公开数据集样本增加 `author` 列（迁移 0024）：上传 CSV 带作者列时入库，样本预览展示
- `GET /models` 增加 `repository_id` / `scope` 过滤参数，前端不必拉全库再筛

## Capabilities

### New Capabilities

- `model-scope-consistency`：模型作用域在预测、风险列表、趋势、导出中口径一致
- `dataset-sample-preview`：公开数据集样本预览包含提交时间与 14 维特征
- `global-training-scope`：全局训练支持指定仓库范围与超参
- `analysis-cancel`：分析任务可取消且保留已入库数据
- `csv-prediction`：用 CSV 提交清单 + 14 维特征做预测
- `dataset-sample-author`：公开数据集样本带作者字段
- `model-list-filter`：模型列表支持按仓库与作用域过滤

### Modified Capabilities

- 无

## Impact

- 接口：`POST /predictions/run`、`GET /repositories/{id}/predictions` 等返回的 `model_scope` 新增
  `dataset` 取值（只影响数据集模型，历史仓库/全局模型返回值不变）；
  `GET /datasets/{id}/samples` 增加两个字段；`POST /models/global` 新增两个可选参数。
- 数据：迁移 0024 为 `dataset_sample` 增加 `author`；`features` / `committed_at` 复用 0022 已有列；
  分析任务新增 `CANCELED` 状态。
- 依赖：新增 `python-multipart`（CSV 预测上传使用 multipart/form-data）。
- 测试：补充数据集作用域、样本字段、全局训练参数、取消任务、CSV 预测五组用例。
- 前端：`REPOSITORY_CANCEL_READY` / `PREDICTION_UPLOAD_READY` 两个开关由前端负责打开。
