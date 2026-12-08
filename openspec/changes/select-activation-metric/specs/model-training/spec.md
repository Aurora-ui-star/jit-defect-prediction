## MODIFIED Requirements

### Requirement: 最优模型登记与生效

系统 SHALL 把评估结果最优的模型登记为当前生效模型。默认以 AUC 作为「最优」口径；训练请求 MAY 指定 `selection_metric=popt`，此时以 Popt 作为口径；指定口径的指标缺失时 MUST 回落到 AUC。

仅当新模型在所选口径下的指标优于当前生效模型的同一口径指标时才替换，否则保留原生效模型并记录本次实验结果。

#### Scenario: 新模型优于当前生效模型
- **WHEN** 新训练模型的所选口径指标高于当前生效模型
- **THEN** 系统把新模型置为生效，并把原生效模型置为非生效

#### Scenario: 新模型不优于当前生效模型
- **WHEN** 新训练模型的所选口径指标不高于当前生效模型
- **THEN** 系统保持当前生效模型不变，仅记录本次模型记录与评估指标

#### Scenario: 尚无生效模型
- **WHEN** 系统中尚不存在任何生效模型，且一次训练已完成
- **THEN** 系统把该次训练的最优模型登记为生效模型

#### Scenario: 按 Popt 选优
- **WHEN** 训练请求显式指定 `selection_metric=popt`，且某个模型 AUC 较低但 Popt 更高
- **THEN** 系统按 Popt 选出该模型作为本批最优

#### Scenario: 指定口径的指标缺失
- **WHEN** 请求指定 `selection_metric=popt`，但本批所有候选都没有 Popt
- **THEN** 系统回落到 AUC 选优，不改变既有行为
