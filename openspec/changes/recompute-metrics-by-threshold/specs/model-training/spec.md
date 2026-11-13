## MODIFIED Requirements

### Requirement: effort-unaware 评估指标

系统 SHALL 在不考虑审查成本的条件下评估模型，至少给出 AUC、F1、Precision、Recall 与 MCC 五项指标；其中 F1、Precision、Recall、MCC 依赖缺陷阈值，AUC 与阈值无关。系统 MUST 记录这四个指标是在哪个阈值下算出的，使指标与判定口径可对应。

#### Scenario: 输出 effort-unaware 指标
- **WHEN** 一个模型在测试集上完成预测
- **THEN** 系统给出该模型的 AUC、F1、Precision、Recall 与 MCC，并记录本次评估使用的阈值

#### Scenario: 阈值变化后指标同步
- **WHEN** 用户把某仓库的缺陷阈值由 0.5 改为 0.8
- **THEN** 系统按 0.8 重算该仓库各模型的 F1、Precision、Recall 与 MCC 并落库，AUC 与 effort-aware 指标保持不变

### Requirement: 模型评估结果查询

系统 SHALL 提供模型评估结果查询，返回全部模型记录的名称、类型、训练时间、评估阈值与各项评估指标，并标识当前生效模型与模型来源（本仓库 / 全局）。

#### Scenario: 查询模型对比结果
- **WHEN** 用户请求查询模型列表
- **THEN** 系统返回全部模型的评估指标与评估阈值，其中当前生效模型被明确标识

#### Scenario: 尚无任何模型记录
- **WHEN** 系统中还没有完成训练的模型
- **THEN** 系统返回空列表与总数 0，不报错

## ADDED Requirements

### Requirement: 阈值变更后重算评估指标

系统 SHALL 在缺陷阈值发生变更时，重算该仓库所有已产出预测的模型的 threshold-dependent 指标，使「风险列表用的阈值」与「评估页展示的指标」保持一致；重算 MUST 以已落库的预测概率与提交真实标签为输入，不得重新训练模型。重算数量 MUST 随阈值更新接口一并返回。

#### Scenario: 修改阈值后重算
- **WHEN** 用户保存新的仓库缺陷阈值，且该仓库有 2 个模型产出过预测
- **THEN** 系统重算这 2 个模型的 F1、Precision、Recall、MCC 并写回，接口返回重算的模型数量

#### Scenario: 仓库尚无预测
- **WHEN** 用户保存阈值，但该仓库还没有任何预测结果
- **THEN** 系统只重分级既有预测（可能为 0 条），重算数量返回 0，不报错

#### Scenario: 重算不改变模型产物
- **WHEN** 阈值变更触发重算
- **THEN** 模型文件、训练配置与生效状态保持不变，只有指标列与评估阈值被更新
