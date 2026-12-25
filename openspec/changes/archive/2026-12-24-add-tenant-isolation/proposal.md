## Why

当前系统是「单租户 + 单进程」假设：账号只是登录门槛，`repository` / `dataset` / `model_run` 都没有归属字段，任何登录用户都能读写全部数据；多副本部署或第二个账号接入时，会出现「看到别人的仓库」「改掉别人的阈值」这类问题，且无法回退。

Sprint 3 之后要支持多人同时使用，因此先把**数据归属**这条地基补上：谁接入的仓库、谁上传的数据集、谁训练的模型，必须只对本人可见可改。

## What Changes

- `repository`、`model_run` 增加非空 `owner_id`；`dataset` 增加可空 `owner_id`（NULL = 内置公开数据集，全局只读）。
- 唯一约束改为租户内唯一：`repository (owner_id, url)`、`dataset (owner_id, dataset_key)`。
- 仓储层所有读写方法强制传 `owner_id`，接口层不再自行拼条件；越权访问统一返回 **404**（不暴露资源是否存在）。
- 内置 Kamei / Jit-Defects4J 数据集保持 `owner_id = NULL`，所有人可读、不可改、不可删；上传的数据集与训练出的数据集模型归属上传者。
- 全局模型改为「每个账号一份」（`model_run.owner_id` 非空，`repository_id` 为空）；原先的系统兜底模型保留为 `owner_id IS NULL` 且只读。
- 迁移 `0028_tenant_owner`：加可空列 → 回填给最早注册的账号 → 收紧 NOT NULL 与唯一索引；提供 downgrade。
- 兼容开关 `JIT_TENANCY_ENABLED`（默认开），关闭时退化为旧的全量可见行为，用于回退。

## Capabilities

### New Capabilities

- `tenant-isolation`: 账号级数据隔离——归属字段、租户内唯一约束、仓储层强制作用域、越权 404、内置数据集全局只读、回填与回滚。

### Modified Capabilities

无。

## Impact

- 数据库：3 张表加列、2 个唯一索引调整；迁移 `0028_tenant_owner`（含回滚）。
- 后端：`backend/app/repositories/*` 全部方法签名增加 `owner_id`；`backend/app/api/v1/endpoints/*` 从登录态取 `owner_id` 传给仓储层；`backend/app/services/*` 中按仓库/数据集查询的入口同步改造。
- 前端：无需改页面，仅在越权时展示「资源不存在」；会话超时行为不变。
- 测试：现有测试夹具需要补 `owner_id`；新增「两个账号互相不可见」「越权 404」「内置数据集只读」用例。
- 不涉及：worker 并发、训练队列、预测串行（分别在后续 change 处理）。
