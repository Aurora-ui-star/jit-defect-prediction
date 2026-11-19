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

### Requirement: 公开数据集独立训练

系统 SHALL 支持用已登记的公开数据集独立训练模型：训练输入为数据集自带的特征列与标签列，MUST NOT 依赖任何仓库的提交或特征。训练 MUST 按提交时间切分训练集与测试集，MUST 只在训练集上拟合归一化区间，并把测试集打分留存用于按阈值重算指标。产出的模型 MUST 登记为跨仓库模型（`repository_id` 为空），可用于任意仓库的预测与解释。

#### Scenario: 用自带特征的数据集训练

- **WHEN** 用户指定一个含 14 维 Kamei 特征列与提交时间列的数据集发起训练
- **THEN** 系统按时间切分样本、训练所选模型，产出的每条模型记录都带 AUC、F1、Precision、Recall、MCC 与 effort-aware 指标，且 `repository_id` 为空

#### Scenario: 数据集缺少特征列

- **WHEN** 用户指定的数据集只有 `commit_hash` 与标签列，没有特征列
- **THEN** 系统返回错误码 `DATASET_FEATURES_MISSING`，不创建任何模型记录

#### Scenario: 数据集缺少提交时间

- **WHEN** 数据集含特征列但缺少提交时间列，无法按时间切分
- **THEN** 系统返回错误码 `DATASET_FEATURES_MISSING`，并在提示中说明缺少提交时间

#### Scenario: 测试集正例不足

- **WHEN** 按时间切分后的测试集正例数低于训练门槛
- **THEN** 系统返回错误码 `INSUFFICIENT_LABELED_SAMPLES`，不启用任何新模型

### Requirement: 类别不平衡处理

经典模型 SHALL 在训练时提高少数类（引入缺陷）的权重；XGBoost MUST 按训练集负正比设置 `scale_pos_weight`，逻辑回归与随机森林 MUST 使用 balanced 类别权重。

#### Scenario: 正例稀少
- **WHEN** 训练集中正例明显少于负例
- **THEN** 经典模型仍使用类别权重训练，Recall/F1 不因多数类主导而退化为 0

### Requirement: 训练预处理选项

训练 SHALL 支持缺失值策略（drop/zero/median/mean）、特征缩放（min-max/z-score）与按训练集方差保留 Top-K 特征。缩放统计与选中特征 MUST 写入模型配置，推理时 MUST 复用同一变换。

#### Scenario: 中位数填充并标准化
- **WHEN** 训练请求指定 `missing_strategy=median` 与 `scaling=standardize`
- **THEN** 缺失单元格用训练候选样本的中位数填充，并按训练集均值/标准差缩放

#### Scenario: 方差特征选择
- **WHEN** 训练请求指定 `feature_selection=variance` 与 `feature_keep=5`
- **THEN** 模型配置记录 5 个选中特征，推理只使用这些列

### Requirement: 公开数据集基准训练

系统 SHALL 支持直接使用公开数据集自带的 14 维特征训练模型，不依赖 Git 仓库或 SZZ 标注。训练 MUST 按提交时间切分训练集与测试集，MUST 复用经典与深度共 8 种模型，并 MUST 记录 AUC/F1/Precision/MCC 与 Popt/Recall@20%LOC 两类指标。基准模型 MUST NOT 自动成为任何仓库的生效模型。

#### Scenario: 在 Kamei 数据集上训练
- **WHEN** 用户在模型训练页选择「公开数据集」、项目与模型并发起基准训练
- **THEN** 系统用数据集自带特征按时间切分训练，返回批次状态、切分数量与各模型指标

#### Scenario: 数据缺失
- **WHEN** 数据集样本缺少标签、提交时间或 14 维特征中的任意一项
- **THEN** 该样本不参与训练；没有可用样本时返回 INSUFFICIENT_LABELED_SAMPLES

#### Scenario: 基准模型作用域
- **WHEN** 一批公开数据集模型训练完成
- **THEN** 这些模型记录 `data_source=public_dataset` 且不改变任何仓库或全局生效模型

#### Scenario: 提升为全局默认
- **WHEN** 用户勾选「训练后把最优模型设为全局默认」或手动点击「设为全局默认」
- **THEN** 该模型成为全局生效模型，仓库没有可用模型时可用于兜底预测
