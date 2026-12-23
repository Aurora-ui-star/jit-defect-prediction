## 1. 模型软删除

- [x] 1.1 `backend/app/models/model_run.py` 增加 `deleted_at` 与索引，迁移 `0032_model_soft_delete`
- [x] 1.2 `backend/app/services/model_management.py` 的删除改为打时间戳 + 取消默认 + 清预测，产物在提交后清理
- [x] 1.3 读取入口统一过滤：`backend/app/repositories/model_run.py` 的三个查询、`backend/app/services/prediction.py` 的审查模型解析、`backend/app/services/model_cleanup.py` 的分组

## 2. 预测保留策略

- [x] 2.1 新增 `backend/app/services/prediction_retention.py`：`latest_prediction_model` / `prune_superseded_predictions` / `prune_for_commits`
- [x] 2.2 `backend/app/offline/inference.py` 的 `persist_predictions` 在提交前调用裁减

## 3. 验证

- [x] 3.1 新增 `backend/tests/test_soft_delete_and_retention.py`（4 例：软删除隐藏、产物清理、按仓库裁预测、已删模型不被选为审查模型）
- [x] 3.2 既有用例按新语义调整（`tests/test_api_management.py`、`tests/test_service_model_cleanup.py`、`tests/test_prediction_locks.py`）
- [x] 3.3 后端全量 `pytest` 通过，`ruff check` / `ruff format --check` 通过，`alembic heads` 单头
