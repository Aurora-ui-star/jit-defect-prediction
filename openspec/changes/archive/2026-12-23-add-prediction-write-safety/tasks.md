# 任务清单

## 1. 仓库级写锁

- [x] 1.1 新增 `backend/app/services/locks.py`：`repository_lock` 上下文管理器（MySQL `GET_LOCK`/`RELEASE_LOCK`，其它方言用进程内锁，10 秒超时）
- [x] 1.2 `backend/app/services/prediction_run.py` 的 `persist_predictions` 调用包进仓库锁
- [x] 1.3 `backend/app/offline/pipeline.py` 的 `_predicting` 把「删除旧预测 + 写入新预测」包进同一把锁

## 2. 清理产物后置

- [x] 2.1 `backend/app/services/model_cleanup.py` 的 `_discard` 改为「只删行、返回产物路径」
- [x] 2.2 `prune_models` 在提交后再逐个删除产物文件，单个失败不影响整体

## 3. 测试

- [x] 3.1 新增 `backend/tests/test_prediction_locks.py`：锁互斥、异常后释放、清理删行与产物
- [x] 3.2 既有 `tests/test_service_model_cleanup.py` 通过

## 4. 验证

- [x] 4.1 后端全量 `pytest` 通过
- [x] 4.2 `ruff check` 与 `ruff format --check` 通过
- [x] 4.3 `openspec validate add-prediction-write-safety --strict` 通过
