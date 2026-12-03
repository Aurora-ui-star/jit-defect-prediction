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

### Requirement: 分析任务可取消

系统 SHALL 允许取消排队中或运行中的分析任务，并保留已入库的数据。

#### Scenario: 取消运行中的任务
- **WHEN** 用户对 `RUNNING` 的仓库调用 `POST /repositories/{id}/cancel`
- **THEN** 返回 `status = "CANCELED"` 与已入库提交数，worker 不再执行后续阶段

#### Scenario: 取消已完成的任务
- **WHEN** 仓库已处于 `DONE` / `FAILED` / `CANCELED`
- **THEN** 接口幂等返回当前状态与已入库提交数，不报错

### Requirement: CSV 提交清单预测

系统 SHALL 支持上传包含 `commit_hash` 与 Kamei 14 维特征的 CSV，用指定模型打分并返回结果。

#### Scenario: 正常预测
- **WHEN** 上传的文件含全部必需列且模型特征集为 `kamei14`
- **THEN** 返回逐行 `risk_probability` / `risk_level`、`predicted`、`skipped` 与 `high_risk`

#### Scenario: 缺少特征列
- **WHEN** 文件缺少任一 Kamei 特征列
- **THEN** 返回 400 `PREDICTION_UPLOAD_INVALID`，消息列出缺少的列

#### Scenario: 语义模型
- **WHEN** `model_run_id` 指向 `kamei14+semantic` 模型
- **THEN** 返回 400 `FEATURE_SET_MISMATCH`，说明 CSV 无法提供语义特征
