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

## 4. 取消分析任务

- [x] 4.1 任务状态新增 `CANCELED`，接口 `POST /repositories/{id}/cancel` 幂等返回状态与已入库提交数
- [x] 4.2 管线每个阶段前检查取消，worker 返回 `CANCELED` 且不标记 FAILED
- [x] 4.3 补测试：取消接口、管线中断、worker 返回状态

## 5. CSV 提交清单预测

- [x] 5.1 新增 `POST /predictions/upload`（multipart：file + model_run_id）
- [x] 5.2 解析 `commit_hash` 与 Kamei 14 维特征（短名/列名均可），跳过非法行
- [x] 5.3 只支持 `kamei14` 模型；缺列/编码错误/无有效行返回 `PREDICTION_UPLOAD_INVALID`
- [x] 5.4 补测试：正常预测、跳过非法行、缺列、语义模型、模型不存在

## 6. 数据集样本作者

- [x] 6.1 迁移 0024 为 `dataset_sample` 增加可空 `author` 列
- [x] 6.2 上传解析识别 `author` / `author_name` / `commit_author` / `developer` / `dev`
- [x] 6.3 `GET /datasets/{id}/samples` 返回 `author`
- [x] 6.4 补测试：CSV 带作者列入库、样本预览返回作者、旧样本为 `null`

## 7. 模型列表过滤

- [x] 7.1 `GET /models` 增加 `repository_id` 与 `scope` 查询参数
- [x] 7.2 补测试：按仓库过滤、按作用域过滤

## 8. 验证

- [x] 8.1 相关后端测试通过，ruff 通过（后端全量 pytest 通过、ruff check/format 通过）
- [x] 8.2 CI 四项全绿（PR #108 已合入 dev，四项 CI success）
