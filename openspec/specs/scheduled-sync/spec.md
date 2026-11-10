# scheduled-sync Specification

## Purpose
定义 worker 定时巡检已分析仓库、比较远端 HEAD 与入库提交、发现新提交后重新排队增量分析的行为，并规定无变化、分析中与默认关闭场景。

## Requirements

### Requirement: 定时巡检新提交

worker SHALL 在开启定时同步后，按配置间隔巡检已分析仓库，拉取新提交并在发现变化时
把仓库重新排队；没有新提交时 MUST NOT 触发重复分析。

#### Scenario: 发现新提交
- **WHEN** 定时同步开启，某仓库远端出现新提交
- **THEN** 下一次巡检把该仓库状态改为 `QUEUED`，由 worker 执行增量分析

#### Scenario: 没有新提交
- **WHEN** 远端 HEAD 与最近入库提交一致
- **THEN** 仓库状态保持 `DONE`，不重新分析

#### Scenario: 仓库正在分析
- **WHEN** 仓库状态为 `RUNNING` 或 `QUEUED`
- **THEN** 巡检跳过该仓库

#### Scenario: 默认关闭
- **WHEN** 未设置 `JIT_SYNC_ENABLED`
- **THEN** worker 不执行定时巡检
