# resource-cleanup Specification

## Purpose
定义模型生效切换、模型删除以及相关预测结果清理的生命周期约束，确保任一时刻只有一个生效模型且删除操作不会留下孤儿预测。

## Requirements

### Requirement: 生效模型切换

系统 SHALL 允许把任一已训练模型切换为当前生效模型，切换后原生效模型 MUST 变为非生效。

#### Scenario: 切换生效模型
- **WHEN** 用户对某条模型记录执行「设为生效」
- **THEN** 该模型 `is_active` 为真，其余模型为假

#### Scenario: 模型不存在
- **WHEN** 用户切换一个不存在的模型
- **THEN** 系统返回 MODEL_RUN_NOT_FOUND

### Requirement: 资源删除

系统 SHALL 支持删除模型、数据集与仓库。删除模型时 MUST 同步删除其产物文件；当前生效模型 MUST 拒绝删除并返回 MODEL_ACTIVE；删除仓库 MUST 级联清理其提交、特征、预测与该仓库训练的模型。

#### Scenario: 删除非生效模型
- **WHEN** 用户删除一条非生效模型记录
- **THEN** 记录与对应 `.pkl` 产物都被删除

#### Scenario: 删除生效模型
- **WHEN** 用户删除当前生效模型
- **THEN** 系统拒绝并返回 MODEL_ACTIVE

#### Scenario: 删除仓库
- **WHEN** 用户删除一个仓库
- **THEN** 该仓库的提交、特征、预测、模型与产物都不残留

#### Scenario: 删除不存在的数据集
- **WHEN** 用户删除不存在的数据集
- **THEN** 系统返回 DATASET_NOT_FOUND

### Requirement: 孤儿产物清理

系统 SHALL 能清理没有对应 model_run 记录的模型产物文件，且不得删除仍有记录的产物。
启动时自动清理 MUST 默认关闭，需通过 `JIT_CLEANUP_ORPHANS_ON_START` 显式开启；即使开启，
当模型表为空时 MUST NOT 删除任何文件（空库无法区分「孤儿」与「连错库 / 刚初始化」）。

#### Scenario: 清理孤儿产物
- **WHEN** 产物目录中存在 `999.pkl` 但没有 id 为 999 的模型记录
- **THEN** 该文件被删除，仍有记录的产物保留

#### Scenario: 库为空时启动清理
- **WHEN** 模型表没有任何记录，而产物目录里有 `.pkl` 文件
- **THEN** 清理不做任何删除，文件全部保留

#### Scenario: 未显式开启启动清理
- **WHEN** 未设置 `JIT_CLEANUP_ORPHANS_ON_START`
- **THEN** 启动时不执行孤儿产物清理
