## Why

仓库管理页目前只能调用 API-02 拉取分页列表，再在前端按 id 过滤出目标仓库；详情页与状态轮询因此没有「单个仓库」的权威数据来源，刷新后还可能和列表口径不一致。前端需要一个按仓库标识直接查询的只读接口。

## What Changes

- 新增仓库详情接口 `GET /api/v1/repositories/{id}`：返回与 API-02 列表项同构的仓库字段，并附带已解析提交数与高风险提交数。
- 仓库不存在时返回 `REPOSITORY_NOT_FOUND`（复用全局错误码，不新增错误码）。
- 不新增数据表、不改变既有接口行为，也不改变写接口的排队与幂等语义。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `repository-analysis`: 新增「仓库详情查询」需求

## Impact

- 接口：新增 1 个只读接口，实现在 `backend/app/api/v1/endpoints/repositories.py`。
- 数据：复用 `repository` / `commit` / `prediction` 三张表，无迁移、无新表。
- 性能：按主键查询 + 两次 count，量级与 API-02 列表项一致。
- 前端：详情页可直接复用列表项的类型与渲染逻辑。
