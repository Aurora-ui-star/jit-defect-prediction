## ADDED Requirements

### Requirement: 样本集导出

系统 SHALL 支持把样本集与特征矩阵导出为 CSV，并允许按特征集类型选择导出内容；导出内容 MUST 同时包含提交标识、缺陷标签与所选特征集的全部特征列。

#### Scenario: 导出样本集
- **WHEN** 用户请求导出某仓库的样本集并指定特征集类型
- **THEN** 系统返回可下载的 CSV，其列依次为提交哈希、作者、提交时间、是否引入缺陷、缺陷类型、Kamei 14 项专家特征与特征集标识；选择语义特征集时再追加语义向量列

#### Scenario: 特征集取值非法
- **WHEN** 请求的 feature_set 不是 kamei14 或 kamei14+semantic
- **THEN** 系统返回错误码 INVALID_FEATURE_SET

#### Scenario: 特征尚未计算完成
- **WHEN** 所选仓库的特征计算尚未完成
- **THEN** 系统返回错误码 FEATURE_NOT_READY

#### Scenario: 请求的仓库不存在
- **WHEN** 请求的仓库标识在系统中不存在
- **THEN** 系统返回错误码 REPOSITORY_NOT_FOUND

#### Scenario: 无可用样本
- **WHEN** 所选特征集下没有任何样本
- **THEN** 系统返回表头完整的空 CSV 或明确提示，而不是报错
