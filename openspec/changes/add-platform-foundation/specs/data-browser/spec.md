## ADDED Requirements

### Requirement: 样本浏览与统计

系统 SHALL 允许按仓库分页浏览已计算出特征的样本，返回提交哈希、作者、提交时间、缺陷标签与 Kamei 14 维特征，并支持按特征集与「仅已标注」过滤；系统 SHALL 提供样本总数、已标注数、缺陷数与正例率统计。

#### Scenario: 分页浏览样本
- **WHEN** 用户请求某仓库的样本列表
- **THEN** 系统按提交时间升序返回一页样本，包含 14 维特征与标签

#### Scenario: 只看已标注样本
- **WHEN** 用户勾选「仅已标注」
- **THEN** 系统只返回 `is_defect_introducing` 非空的样本

#### Scenario: 查看样本统计
- **WHEN** 用户打开数据集页
- **THEN** 系统返回总数、已标注数、缺陷数与正例率，数值与样本列表口径一致

#### Scenario: 特征集取值非法
- **WHEN** 用户传入不支持的特征集标识
- **THEN** 系统返回 INVALID_FEATURE_SET
