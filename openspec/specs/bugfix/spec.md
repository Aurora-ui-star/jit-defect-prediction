# bugfix Specification

## Purpose
明确归因方法不受支持时的反馈，确保训练任务结束后释放并发名额。前端据此提示用户更换解释方法，避免已结束的任务阻塞后续训练。

## Requirements

### Requirement: 不支持的归因方式明确返回

当模型需要历史序列（LSTM/CNN/Transformer）而当前归因方式无法提供时，
提交详情 SHALL 返回 `attribution_available=false` 与可读原因，
不得抛异常或在日志刷异常栈。

#### Scenario: 序列模型查看归因
- **WHEN** 用 LSTM 模型预测后查看提交详情
- **THEN** `top_factors` 为空，`attribution_available=false`，`attribution_note` 说明不支持
- **AND** 服务端只记录一条 info 日志

### Requirement: 训练任务结束即释放配额

线程模式训练批次 SHALL 在成功或失败后把对应 `training_job` 置为终态，
使账号与全库活跃任务计数恢复。

#### Scenario: 连续训练
- **WHEN** 同一账号连续发起并完成 2 次训练
- **THEN** `training_job` 无遗留 PENDING，第 3 次训练可正常发起
