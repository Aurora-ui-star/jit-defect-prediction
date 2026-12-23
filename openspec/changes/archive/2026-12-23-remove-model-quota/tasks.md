# 任务

- [x] 1.1 删除 `backend/app/services/quotas.py` 中的 `_count_models`、`ensure_model_quota` 与 `ModelRun` 导入，并更新模块文档
- [x] 1.2 删除 `backend/app/api/v1/endpoints/training.py` 中模型配额的 import 与调用
- [x] 1.3 删除 `backend/app/core/config.py` 的 `quota_max_models` 与 `.env.example` 的 `JIT_QUOTA_MAX_MODELS`
- [x] 1.4 同步修正 `openspec/changes/add-audit-and-quota/` 中模型配额相关描述
- [x] 2.1 在 `backend/tests/test_api_training.py` 增加大量模型记录下训练不被配额拒绝的回归用例
- [x] 2.2 运行 ruff 与定向 pytest（`tests/test_api_training.py`、`tests/test_audit_and_quota.py`）
- [x] 2.3 全仓确认无残留 `quota_max_models` / `ensure_model_quota` / `JIT_QUOTA_MAX_MODELS` 引用
