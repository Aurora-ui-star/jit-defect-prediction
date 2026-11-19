# model-training Specification

## Purpose
基于特征样本训练缺陷预测模型，输出缺陷概率，并用 effort-unaware 与 effort-aware 两类指标评估模型，登记当前生效模型以支撑在线预测服务。

## Requirements

### Requirement: 多类模型训练

系统 SHALL 支持训练不少于 2 类、合计不少于 8 种缺陷预测模型，覆盖经典机器学习模型与深度学习模型；训练 MUST 在指定特征集上进行，并为每个「模型 × 特征集」组合分别产出评估结果。

#### Scenario: 完成 8 种模型训练
- **WHEN** 训练任务在满足最小样本量的数据集与某个特征集上启动
- **THEN** 系统产出 8 种模型的训练结果，且每种模型都有对应的评估指标

#### Scenario: 训练过程失败
- **WHEN** 某个模型的训练过程异常终止
- **THEN** 系统记录该模型训练失败的状态与原因，且不影响其余模型继续训练

### Requirement: effort-unaware 评估指标

系统 SHALL 在不考虑审查成本的条件下评估模型，至少给出 AUC、F1、Precision 与 MCC 四项指标。

#### Scenario: 输出 effort-unaware 指标
- **WHEN** 一个模型在测试集上完成预测
- **THEN** 系统给出该模型的 AUC、F1、Precision 与 MCC

### Requirement: effort-aware 评估指标

系统 SHALL 在固定审查预算条件下评估模型，至少给出 Popt 与 Recall@20%LOC 两项指标。

#### Scenario: 输出 effort-aware 指标
- **WHEN** 一个模型在测试集上完成预测
- **THEN** 系统给出该模型的 Popt 与 Recall@20%LOC

### Requirement: 模型评估结果查询

系统 SHALL 提供模型评估结果查询，返回全部模型记录的名称、类型、训练时间与各项评估指标，并标识当前生效模型。

#### Scenario: 查询模型对比结果
- **WHEN** 用户请求查询模型列表
- **THEN** 系统返回全部模型的评估指标，其中当前生效模型被明确标识

#### Scenario: 尚无任何模型记录
- **WHEN** 系统中还没有完成训练的模型
- **THEN** 系统返回空列表与总数 0，不报错

### Requirement: 最优模型登记与生效

系统 SHALL 把评估结果最优的模型登记为当前生效模型；仅当新模型的 AUC 优于当前生效模型时才替换，否则保留原生效模型并记录本次实验结果。

#### Scenario: 新模型优于当前生效模型
- **WHEN** 新训练模型的 AUC 高于当前生效模型
- **THEN** 系统把新模型置为生效，并把原生效模型置为非生效

#### Scenario: 新模型不优于当前生效模型
- **WHEN** 新训练模型的 AUC 不高于当前生效模型
- **THEN** 系统保持当前生效模型不变，仅记录本次模型记录与评估指标

#### Scenario: 尚无生效模型
- **WHEN** 系统中尚不存在任何生效模型，且一次训练已完成
- **THEN** 系统把该次训练的最优模型登记为生效模型

### Requirement: 指标列过滤

系统 SHALL 支持在查询模型评估结果时按指标名过滤返回的指标列；未指定过滤条件时返回全部指标。系统 MUST 对非法的指标名给出明确错误，不得静默忽略。

#### Scenario: 默认返回全部指标
- **WHEN** 用户未指定 `metrics` 参数查询模型列表
- **THEN** 系统返回全部评估指标字段

#### Scenario: 按勾选指标过滤
- **WHEN** 用户指定 `metrics=auc,mcc` 查询模型列表
- **THEN** 系统只返回 `auc` 与 `mcc` 两项指标，其余指标字段省略

#### Scenario: 非法指标名
- **WHEN** 用户指定的 `metrics` 包含不存在的指标名
- **THEN** 系统返回错误码 `INVALID_METRIC`，并在提示中指出非法键名
