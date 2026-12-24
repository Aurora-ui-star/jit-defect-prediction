## 1. 后端移除配额

- [x] 1.1 删除 `backend/app/services/quotas.py`
- [x] 1.2 删除 `repositories.py` / `datasets.py` 中 `ensure_*_quota` 的 import 与调用
- [x] 1.3 删除 `backend/app/core/config.py` 的 `quota_max_repositories`、`quota_max_datasets` 及注释
- [x] 1.4 删除 `.env.example` 的 `JIT_QUOTA_MAX_REPOSITORIES`、`JIT_QUOTA_MAX_DATASETS`，并同步检查本地 `.env`
- [x] 1.5 删除 `backend/app/core/errors.py` 中 `QUOTA_EXCEEDED` 错误码、状态映射与默认文案

## 2. 规范与文档

- [x] 2.1 新增 `specs/repository-analysis/spec.md`：仓库接入不受数量配额限制
- [x] 2.2 新增 `specs/dataset-upload/spec.md`：数据集上传与导入不受数量配额限制
- [x] 2.3 修改 `specs/model-training/spec.md`：移除旧的配额场景，改为不设资源数量配额
- [x] 2.4 更新 `openspec/changes/add-audit-and-quota` 的 spec/proposal/design/tasks，去掉配额需求与描述
- [x] 2.5 更新 `docs/并发与多租户设计方案.md` 中的配额落地描述

## 3. 测试与系统测试材料

- [x] 3.1 更新 `backend/tests/test_audit_and_quota.py`：移除配额超限断言，补仓库数超过原上限仍可创建的回归用例
- [x] 3.2 在 `backend/tests/test_api_datasets.py` 补数据集数量超过原上限仍可上传/导入的回归用例
- [x] 3.3 更新 `system_test/build_test_cases.py` 的 ST-042 预期与执行路径，并同步重新生成 `system_test/test_cases.xlsx`（保留既有结果数据）
- [x] 3.4 全仓检索确认无残留 `ensure_repository_quota` / `ensure_dataset_quota` / `quota_max_repositories` / `quota_max_datasets` / `JIT_QUOTA_MAX_REPOSITORIES` / `JIT_QUOTA_MAX_DATASETS` / `QUOTA_EXCEEDED`

## 4. 验证

- [x] 4.1 `backend` 下运行 `ruff check . --no-cache` 与 `ruff format --check . --no-cache`
- [x] 4.2 运行受影响 pytest：`tests/test_audit_and_quota.py`、`tests/test_api_datasets.py`、`tests/test_api_repositories.py`
- [x] 4.3 `openspec validate remove-resource-quotas --strict` 与 `openspec validate --all` 通过
- [x] 4.4 勾选本任务并归档 change
