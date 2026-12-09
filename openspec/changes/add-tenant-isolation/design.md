## Context

当前所有业务表都没有归属字段，账号只用来校验登录。`backend/app/api/deps.py:16` 的 `get_current_user` 只返回用户对象，接口层拿不到「该看谁的数据」这一概念；仓储层（`backend/app/repositories/*`）的方法签名里也没有账号参数，因此不可能在类型层面保证不漏。

同时现有唯一约束是全局的：`repository.url` 唯一意味着两个账号接入同一个 GitHub 地址会直接冲突；`dataset.dataset_key` 唯一意味着同名上传互相覆盖。

约束：本次不改 worker、训练队列与预测串行（后续 change），也不引入 Redis 之类的额外组件；MySQL 8 与 SQLite（测试）都要能跑。

## Goals / Non-Goals

**Goals**

- 两个账号的数据互不可见、互不可改，越权统一 404。
- 仓储层强制作用域，让「漏加 owner 条件」在类型检查或测试阶段就暴露。
- 存量数据一次性回填，迁移可回滚。
- 提供 `JIT_TENANCY_ENABLED` 开关，出问题能立刻退回旧行为。

**Non-Goals**

- 团队/组织共享（字段预留 `team_id`，本期不使用）。
- 细粒度 RBAC（只区分普通用户与管理员）。
- worker 并发、训练队列、预测与清理竞态（三个后续 change）。

## Decisions

### 决策 1：只给三张主表加 owner，从属表靠 join

`repository`、`model_run` 非空，`dataset` 可空（NULL = 内置）。`commit` / `feature_vector` / `prediction` / `cleaning_run` / `training_epoch` 不加 `owner_id`。

理由：从属数据加冗余 owner 会出现「两处不一致」（例如仓库转移归属后，旧的提交仍指向原账号）。用 `repository_id` join 校验只有一层 join，且这些表本来就有索引。代价是聚合查询多一次 join，可接受。

### 决策 2：仓储层强制参数，而不是在接口里拼 where

所有 `RepositoryRepo` / `DatasetRepo` / `ModelRunRepo` 的读写方法都要求显式传 `owner_id`，内部统一拼条件。接口层只负责从登录态取值。

否决「中间件改写 SQL」（隐式、难调试）与「每个 endpoint 自己加过滤」（一定会漏）。

### 决策 3：越权返回 404 而不是 403

403 等于告诉调用方「这个 id 存在，只是你没权限」，会泄露资源存在性。统一按「不存在」处理。

### 决策 4：全局模型按账号各一份

`model_run.owner_id` 非空，`repository_id` 为空即「该账号的全局模型」。原先的系统兜底模型保留为 `owner_id IS NULL` 且只读，用于新账号没有任何模型时的兜底展示。

理由：全局模型是用全部仓库样本训练出来的，含别人的数据，不能共享。

### 决策 5：迁移分三步，回填对象是最早注册账号

`0028_tenant_owner`：加可空列 → `UPDATE ... SET owner_id = (SELECT MIN(id) FROM user)` → 建唯一索引 → `batch_alter_table` 收紧 NOT NULL。没有账号时直接抛错中止。

三步的理由：MySQL 不能对已有数据的表直接加非空无默认列；分步后每步都可行，且中间状态可回滚。

### 决策 6：开关放在配置，默认开

`settings.tenancy_enabled`（env `JIT_TENANCY_ENABLED`，默认 `true`）。关闭时仓储层跳过 owner 过滤，行为回到升级前，用于线上回退。

## Risks / Trade-offs

- **回填不完整** → 出现「一半可见一半不可见」。缓解：迁移脚本打印回填行数，测试断言 `owner_id IS NULL` 的行数为 0。
- **改造面大**（几乎所有仓储方法与服务）→ 一次 PR 改动 30+ 文件。缓解：机械替换 + 现有测试全量回归；先把方法签名改成必填，编译期就能发现漏改。
- **性能**：每个查询多一个 `owner_id` 条件。缓解：补 `(owner_id, id)`、`(owner_id, url)` 索引。
- **SQLite**：`batch_alter_table` 在 SQLite 上会重建表，需确认索引与数据保留；迁移测试要覆盖 SQLite 与 MySQL 双向。
- **开关语义**：关闭后旧数据仍带 owner，只是不参与过滤；重新打开立即生效，无数据迁移成本。

## Migration Plan

1. 备份数据库（`mysqldump`）。
2. 执行 `alembic upgrade head`（0028）。
3. 校验：`SELECT COUNT(*) FROM repository WHERE owner_id IS NULL` 为 0；`SELECT COUNT(*) FROM dataset WHERE owner_id IS NULL` 等于内置数据集数量。
4. 发布后端；前端无需变更。
5. 回滚：`alembic downgrade -1`，再回退代码版本。

## Open Questions

- 管理员账号是否允许跨租户只读？本期先不做管理端接口，仅保留 `is_admin` 字段与判断入口。
