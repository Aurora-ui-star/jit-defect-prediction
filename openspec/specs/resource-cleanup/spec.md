# resource-cleanup Specification

## Purpose
定义模型、数据集与仓库删除时的清理口径，覆盖生效模型自动接替、预测结果清理与产物文件删除，确保删除操作不会留下孤儿数据或不可用的兜底模型。

## Requirements

### Requirement: 资源删除

系统 SHALL 支持删除模型、数据集与仓库。删除模型时 MUST 同步删除其产物文件；若删除的是当前生效模型，系统 MUST 自动选择同作用域 AUC 次优模型接替；删除仓库 MUST 级联清理其提交、特征、预测与该仓库训练的模型。

#### Scenario: 删除模型
- **WHEN** 用户删除一条模型记录
- **THEN** 记录与对应 `.pkl` 产物都被删除

#### Scenario: 删除生效模型
- **WHEN** 用户删除当前生效模型
- **THEN** 系统删除该记录，并把同作用域 AUC 次高的剩余模型设为生效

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
