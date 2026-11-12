## Why

图 3⑥ 要求风险阈值可配置。当前 HIGH / MEDIUM 阈值写死在 `config.py` 的
`risk_threshold_high` / `risk_threshold_medium`，用户把阈值调成 0.5 后同一仓库的
HIGH 数量应明显增加，但现在无法配置，也无法对已有预测重新分级。

## What Changes

- `repository` 增加 `threshold_high` / `threshold_medium` 两列，为空时沿用全局设置。
- 新增 `PUT /repositories/{id}/threshold`：校验 `medium < high`，保存后**重算该仓库
  存量预测的风险等级**，让改动立即可见。
- 仓库详情 / 列表响应返回生效阈值。
- 预测落库（离线 pipeline）按仓库阈值分级，没有配置时用全局默认。

## Capabilities

### New Capabilities

- `risk-thresholds`：仓库级风险阈值配置与存量预测重分级

### Modified Capabilities

- 无

## Impact

- 数据：新增 2 列（迁移 0016），旧仓库为空表示沿用全局设置。
- 接口：新增 1 个写接口；既有仓库响应增加 2 个字段。
- 前端：风险阈值配置入口可读 `threshold_high/medium` 并调用 PUT。
