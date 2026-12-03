## ADDED Requirements

### Requirement: 模型作用域口径一致

预测、风险列表、趋势、分布与导出 SHALL 使用同一套模型作用域判定，数据集训练出的模型
作用域为 `dataset`，不得被标成 `global`。

#### Scenario: 用数据集模型预测
- **WHEN** 用户选择数据集模型对某仓库执行预测
- **THEN** `POST /predictions/run` 返回 `model_scope = "dataset"`

#### Scenario: 风险列表展示数据集模型
- **WHEN** 某仓库的预测由数据集模型产出
- **THEN** 风险列表、趋势、分布与导出的 `model_scope` 均为 `dataset`

### Requirement: 公开数据集样本预览

`GET /datasets/{id}/samples` SHALL 返回样本的提交时间与 14 维特征（若已解析）。

#### Scenario: 带特征的样本
- **WHEN** 上传的 CSV 包含提交时间与 Kamei 14 维特征
- **THEN** 样本列表返回 `committed_at` 与 `features`，前端可直接展示

#### Scenario: 只有哈希与标签的旧样本
- **WHEN** 数据集只有 `commit_hash` / `is_defect_introducing`
- **THEN** 两个字段返回 `null`，接口不报错

### Requirement: 全局训练支持仓库范围与超参

`POST /models/global` SHALL 接受 `repository_ids` 与 `hyperparams`，并把实际使用的范围写入模型配置。

#### Scenario: 只使用指定仓库训练
- **WHEN** 请求携带 `repository_ids`
- **THEN** 只用这些仓库的已标注样本训练，模型 `config.repository_ids` 记录该范围

#### Scenario: 不限定仓库
- **WHEN** 请求不带 `repository_ids`
- **THEN** 行为与现状一致，使用全部仓库样本
