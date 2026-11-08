## Why

图 3⑨ 的多形态入口本期不做，但要求保留「新提交自动进入系统」的最小能力。
现在只有用户点「同步」才会拉取新提交，没有定时巡检。

## What Changes

- worker 增加定时同步模式：每 N 秒对已分析（`DONE`）仓库执行 `git pull`；
- 远端 HEAD 与最近入库提交不同则把仓库改回 `QUEUED`，由现有管线做增量分析；
- 没有新提交不重复分析；排队中 / 运行中 / 失败的仓库不巡检；
- 开关与间隔通过环境变量配置：`JIT_SYNC_ENABLED`（默认关闭）、`JIT_SYNC_INTERVAL_SECONDS`（默认 1800）；
- CLI 支持 `--sync` / `--sync-interval` 覆盖。

## Capabilities

### New Capabilities

- `scheduled-sync`：worker 定时巡检仓库并自动重新排队

### Modified Capabilities

- 无

## Impact

- 运行：仅 worker 进程行为变化，默认关闭，不影响现有部署；
- 流量：开启后会周期性执行 `git pull`，对仓库数量与网络有要求；
- 数据：复用现有分析管线，不新增表。
