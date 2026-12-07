## Purpose

定义账号级数据隔离的边界与规则：哪些数据必须有归属、越权访问如何响应、内置公共资源如何只读共享、以及存量数据回填与回滚方式。

## ADDED Requirements

### Requirement: 资源必须归属到账号

系统 SHALL 为每个仓库、模型、上传数据集记录归属账号；未登录请求 MUST 被拒绝。

- `repository.owner_id` MUST NOT 为空，取值为接入该仓库的账号。
- `model_run.owner_id` MUST NOT 为空，取值为发起训练的账号。
- `dataset.owner_id` MAY 为空，为空表示内置公开数据集；非空表示该账号上传的数据集。
- `commit` / `feature_vector` / `prediction` / `cleaning_run` / `training_epoch` MUST NOT 单独记录归属，一律通过所属 `repository_id` 校验。

#### Scenario: 账号 A 接入仓库

- **WHEN** 账号 A 通过 `POST /api/v1/repositories` 接入一个仓库
- **THEN** 该仓库 `owner_id` 为 A 的账号标识，A 可在仓库列表中看到它

#### Scenario: 未登录访问

- **WHEN** 未携带令牌请求 `GET /api/v1/repositories`
- **THEN** 返回 401 `UNAUTHORIZED`，不返回任何数据

### Requirement: 数据查询按账号隔离

系统 SHALL 保证任何列表、详情、导出接口只返回当前账号拥有的数据；越权访问 MUST 返回 404。

- 仓储层的仓库、数据集、模型查询方法 MUST 强制接收 `owner_id` 参数，缺省不可调用。
- 属于其他账号的资源 MUST 按「不存在」处理，返回 404 `REPOSITORY_NOT_FOUND` / `DATASET_NOT_FOUND` / `MODEL_NOT_FOUND`。
- 导出 CSV、下载模型、查看预测与趋势 MUST 复用同一套归属校验。

#### Scenario: 访问别人的仓库

- **WHEN** 账号 B 请求 `GET /api/v1/repositories/{A 的仓库 id}`
- **THEN** 返回 404，响应体 code 为 `REPOSITORY_NOT_FOUND`

#### Scenario: 列表只含自己的仓库

- **WHEN** 账号 A 与账号 B 各自接入一个仓库后，A 请求 `GET /api/v1/repositories`
- **THEN** 返回结果中只包含 A 的仓库，`total` 为 1

#### Scenario: 导出的归属校验

- **WHEN** 账号 B 请求导出 A 的仓库的预测 CSV
- **THEN** 返回 404，不产生文件流

### Requirement: 租户内唯一约束

系统 SHALL 把原先全局唯一的业务键改为租户内唯一。

- `repository.url` 的唯一约束 MUST 改为 `(owner_id, url)`，允许两个账号接入同一个仓库地址。
- `dataset.dataset_key` 的唯一约束 MUST 改为 `(owner_id, dataset_key)`；`owner_id` 为空的记录之间仍按 `dataset_key` 唯一。

#### Scenario: 两个账号接入同一仓库

- **WHEN** A 与 B 先后接入 `https://github.com/psf/requests`
- **THEN** 两次接入都成功，各自生成一条仓库记录，互不冲突

#### Scenario: 同名数据集上传

- **WHEN** A 与 B 各自上传名为 `my-labels` 的数据集
- **THEN** 两条记录共存，`dataset_key` 相同但 `owner_id` 不同

### Requirement: 内置数据集全局只读

系统 SHALL 让内置公开数据集对所有账号可读、不可修改、不可删除。

- 内置数据集的 `owner_id` MUST 为空。
- 任何账号删除或覆盖内置数据集的请求 MUST 返回 403 `FORBIDDEN` 或 404，不得静默成功。
- 用内置数据集训练出的模型 MUST 归属发起训练的账号。

#### Scenario: 用内置数据集训练

- **WHEN** 账号 A 用内置 `kamei2013_jit` 训练一个模型
- **THEN** 训练成功，模型记录 `owner_id` 为 A，B 看不到该模型

#### Scenario: 删除内置数据集

- **WHEN** 账号 A 请求 `DELETE /api/v1/datasets/{内置数据集 id}`
- **THEN** 返回 403，数据保持不变

### Requirement: 存量数据回填与回滚

系统 SHALL 在迁移中一次性完成归属回填，并提供可执行的降级路径。

- 迁移脚本 MUST 先加可空列、再回填、最后收紧为非空并建索引。
- 回填对象 MUST 为最早注册的账号；无账号时 MUST 报错并中止迁移，不得写入空归属。
- 回滚 MUST 能删除新增列与索引，且不破坏原有数据。

#### Scenario: 有存量数据时执行迁移

- **WHEN** 数据库已有 3 个仓库、2 个数据集且存在 1 个账号
- **THEN** 迁移后这些记录的 `owner_id` 均指向该账号，唯一索引创建成功

#### Scenario: 回滚迁移

- **WHEN** 执行 `alembic downgrade -1`
- **THEN** `owner_id` 列与新增索引被移除，仓库与数据集记录仍然存在

### Requirement: 兼容开关

系统 SHALL 提供 `JIT_TENANCY_ENABLED` 开关，默认开启；关闭时 MUST 退化为旧的全量可见行为。

#### Scenario: 关闭开关

- **WHEN** 环境变量 `JIT_TENANCY_ENABLED=false` 且服务重启
- **THEN** 列表接口不再按账号过滤，行为与升级前一致
