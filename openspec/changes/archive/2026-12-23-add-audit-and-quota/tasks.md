## 1. 数据模型与迁移

- [x] 1.1 新增 `backend/app/models/audit_log.py`，字段 `owner_id` / `action` / `target_type` / `target_id` / `detail` / `created_at`，并为 `(owner_id, created_at)`、`action` 建索引
- [x] 1.2 新增迁移 `backend/alembic/versions/0031_audit_log.py`，在 MySQL 与 SQLite 上均可 upgrade

## 2. 服务层

- [x] 2.1 新增 `backend/app/services/audit.py` 的 `record()`，异常吞掉并记 warning
- [x] 2.2 资源数量配额已按 `remove-resource-quotas` 移除，不再提供 quota 服务

## 3. 接口层

- [x] 3.1 `repositories`：创建、删除与阈值调整写审计（不设数量配额）
- [x] 3.2 `datasets`：导入/上传、删除写审计（不设数量配额）
- [x] 3.3 `models`：删除写审计
- [x] 3.4 `training`：发起训练并写审计（不设数量配额）
- [x] 3.5 新增 `GET /api/v1/audit-logs`（分页、按 action 过滤、仅本人）并注册到受保护路由

## 4. 配置与文档

- [x] 4.1 资源数量配额配置与 `QUOTA_EXCEEDED` 错误码已按后续需求移除
- [x] 4.2 `.env.example` 不包含资源数量配额变量
- [x] 4.3 `docs/并发与多租户设计方案.md` 标注审计已落地、数量配额已移除

## 5. 验证

- [x] 5.1 新增 `backend/tests/test_audit_and_quota.py`（审计留痕、按账号隔离、按 action 过滤、大量资源仍可创建）
- [x] 5.2 后端全量 `pytest` 通过，`ruff check` / `ruff format --check` 通过
- [x] 5.3 错误码目录与核心表集合断言同步（34 个错误码、`audit_log` 入表）
