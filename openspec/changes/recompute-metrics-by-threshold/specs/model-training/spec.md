## ADDED Requirements

### Requirement: 评估指标随风险阈值重算

系统 SHALL 在查询模型评估结果时，按该模型所属仓库当前生效的 `threshold_high` 重新计算 F1、Precision 与 Recall；全局模型 MUST 使用全局默认阈值。阈值变更后，再次查询的结果 MUST 反映新阈值，无需重新训练。

AUC 与 effort-aware 指标（Popt、Recall@20%LOC）MUST 保持训练时的值，不随阈值变化。

对没有留存测试集打分的模型记录，系统 MUST 返回训练时存下的指标值，并将 `threshold` 返回为 `null`，不得伪造成按当前阈值计算的结果。

#### Scenario: 调低阈值后指标变化

- **WHEN** 某仓库的 `threshold_high` 由 0.7 调整为 0.5，用户重新查询模型评估结果
- **THEN** 该仓库模型的 F1、Precision 与 Recall 按 0.5 重新计算并返回，AUC 保持不变

#### Scenario: 全局模型使用默认阈值

- **WHEN** 查询一条 `repository_id` 为空的全局模型记录
- **THEN** 其 F1、Precision、Recall 按全局默认 `risk_threshold_high` 计算，响应中的 `threshold` 为该值

#### Scenario: 历史记录没有测试集打分

- **WHEN** 一条模型记录是在本变更之前训练的，没有 `test_scores`
- **THEN** 系统返回该记录存储的 F1 与 Precision，`recall` 为 `null`，`threshold` 为 `null`
