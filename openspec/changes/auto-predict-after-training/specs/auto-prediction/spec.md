## ADDED Requirements

### Requirement: 训练完成后自动预测

系统 SHALL 在训练批次完成后，自动使用本批 AUC 最高的模型对训练仓库执行一次预测，
使风险列表无需手动操作即可查看结果。

#### Scenario: 训练成功后自动预测
- **WHEN** 一次训练批次完成且至少有一个模型状态为 DONE
- **THEN** 系统用 AUC 最高的模型预测该仓库的提交，风险列表可立即查到结果

#### Scenario: 自动预测失败
- **WHEN** 预测阶段抛错（如产物缺失）
- **THEN** 训练批次仍正常返回，`config.auto_prediction` 记录错误信息，不把批次判为失败

#### Scenario: 关闭自动预测
- **WHEN** 请求中包含 `auto_predict=false`
- **THEN** 训练完成后不执行预测
