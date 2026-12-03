## 1. 模型作用域

- [x] 1.1 `prediction_run.run_prediction` 对 `repository_id` 为空的模型使用 `scope_of()`
- [x] 1.2 `prediction.resolve_review_model` 同上，风险列表/趋势/分布/导出跟随
- [x] 1.3 补测试：数据集模型在 `POST /predictions/run` 与风险列表中返回 `dataset`

## 2. 公开数据集样本预览

- [x] 2.1 `GET /datasets/{id}/samples` 返回 `committed_at` 与 `features`
- [x] 2.2 补测试：有特征/时间时返回原值，缺失时为 `null`

## 3. 全局训练参数

- [x] 3.1 `GlobalTrainRequest` 接收 `repository_ids` 与 `hyperparams`
- [x] 3.2 服务层按 `repository_ids` 过滤样本，超参传入训练并记录到 `config`
- [x] 3.3 补测试：指定仓库时只使用这些仓库样本，`config.repository_ids` 与 `hyperparams` 可追溯

## 4. 验证

- [x] 4.1 相关后端测试通过，ruff 通过（后端全量 pytest 通过、ruff check/format 通过）
- [ ] 4.2 CI 四项全绿（提交 PR 后等待）
