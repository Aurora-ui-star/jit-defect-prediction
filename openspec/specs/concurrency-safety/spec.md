# concurrency-safety Specification

## Purpose
保障多用户并发操作下的状态一致：同一仓库训练互斥、任务状态流转安全，并避免并发请求互相覆盖或破坏已有数据。

## Requirements

### Requirement: 训练批次并发唯一

同一仓库在同一时刻只允许一个训练批次；并发提交时 SHALL 只放行一个，其余返回 409。

#### Scenario: 5 个请求同时训练同一仓库
- **WHEN** 5 个并发请求同时提交训练
- **THEN** 1 个成功、4 个返回 `REPO_ALREADY_ANALYZING`（409）

### Requirement: 预测写库并发安全

并发的预测请求 SHALL 不因写库冲突返回 500，且结果按仓库隔离。

#### Scenario: 10 个线程同时预测同一仓库
- **WHEN** 10 个线程同时调用 `POST /predictions/run`
- **THEN** 全部返回 200，预测条数一致，无串号
