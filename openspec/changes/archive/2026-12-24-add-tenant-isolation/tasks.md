# Tasks

## 1. 模型与迁移

- [x] 1.1 `backend/app/models/repository.py` 增加 `owner_id: Mapped[int] = mapped_column(ForeignKey("user.id"), nullable=False, index=True)`，唯一约束改 `UniqueConstraint("owner_id", "url", name="uq_repository_owner_url")`
- [x] 1.2 `backend/app/models/dataset.py` 增加 `owner_id: Mapped[int | None]`，唯一约束改 `UniqueConstraint("owner_id", "dataset_key", name="uq_dataset_owner_key")`
- [x] 1.3 `backend/app/models/model_run.py` 增加 `owner_id: Mapped[int]`（外键 `user.id`，索引）
- [x] 1.4 新增迁移 `backend/alembic/versions/0028_tenant_owner.py`（down_revision `0027_model_run_evaluated_at`）：加可空列 → 用最早注册账号回填 → 建 `(owner_id, url)`、`(owner_id, dataset_key)` 唯一索引 → `batch_alter_table` 收紧非空；无账号时抛错中止
- [x] 1.5 downgrade 删除索引与列，保持数据可读

## 2. 仓储层作用域

- [x] 2.1 `backend/app/repositories/repository.py`：`get` / `list` / `find_by_url` / `create` / `update` / `delete` 全部要求 `owner_id` 参数
- [x] 2.2 `backend/app/repositories/dataset.py`：读取时 `owner_id` 匹配「本人或 NULL」，写入必须是本人
- [ ] 2.3 `backend/app/repositories/model_run.py`：`get` / `list_by_*` / `get_active*` / `global_model` 按 `owner_id` 过滤（当前在接口层用 `owned_model` 与 `owner_id in (None, owner)` 过滤，仓储层保持无状态）
- [ ] 2.4 新增 `backend/app/repositories/scope.py`（或等价工具）：`owner_scope(principal)` 返回过滤条件，`JIT_TENANCY_ENABLED=false` 时返回空条件
- [ ] 2.5 未传 `owner_id` 的调用点全部补齐，确保 `ruff` 与类型检查无遗漏

## 3. 接口层

- [x] 3.1 `backend/app/api/deps.py` 的 `get_current_user` 返回 `Principal(user_id, is_admin)`，并新增 `get_principal` 依赖
- [x] 3.2 `backend/app/api/v1/endpoints/repositories.py`：列表、详情、创建、更新、删除、阈值、清理全部按 `principal.user_id` 过滤；越权 404
- [x] 3.3 `backend/app/api/v1/endpoints/datasets.py`：上传写 `owner_id`；列表返回「本人 + 内置」；删除只允许本人（内置 403）
- [x] 3.4 `backend/app/api/v1/endpoints/models.py`、`predictions.py`、`training.py`、`samples.py`、`trend.py`、`distribution.py`：从仓库/模型反查 owner，越权 404
- [ ] 3.5 `backend/app/services/*` 中直接查表的入口（训练批次、预测、趋势、导出、清洗）传 owner

## 4. 配置与文档

- [x] 4.1 `backend/app/core/config.py` 增加 `tenancy_enabled: bool = True`（env `JIT_TENANCY_ENABLED`）
- [x] 4.2 `.env.example` 增加 `JIT_TENANCY_ENABLED=true` 与说明
- [x] 4.3 `docs/并发与多租户设计方案.md` 标注 P0 已落地

## 5. 验证

- [x] 5.1 `alembic upgrade head` 在空 SQLite 与现有 MySQL 上通过；`alembic heads` 单头 `0028_tenant_owner`（`downgrade -1` 尚未实测）
- [x] 5.2 新增用例：两个账号各接入一个仓库后互相看不到（列表 `total` 各自为 1）
- [x] 5.3 新增用例：A 访问 B 的仓库详情 / 预测 / 导出均返回 404
- [x] 5.4 新增用例：两个账号可接入同一 URL；同名数据集互不冲突
- [x] 5.5 新增用例：内置数据集只读（删除返回 403），用内置数据集训练出的模型归属本人
- [x] 5.6 新增用例：`JIT_TENANCY_ENABLED=false` 时列表不过滤（回退行为可用）
- [x] 5.7 `pytest` 全量、`ruff check` / `ruff format --check` 通过
- [x] 5.8 前端 `npx tsc -b` 通过；`vitest` 未跑（本轮未改前端，接口契约不变）
- [x] 5.9 `openspec validate add-tenant-isolation --strict` 通过
