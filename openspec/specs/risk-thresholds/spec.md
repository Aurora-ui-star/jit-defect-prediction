# risk-thresholds Specification

## Purpose
定义仓库级 HIGH / MEDIUM 风险阈值配置、阈值合法性校验以及配置变更后对既有预测重新分级的规则，未配置时必须沿用全局设置。

## Requirements

### Requirement: 仓库级风险阈值

系统 SHALL 允许按仓库配置 HIGH / MEDIUM 风险阈值；未配置时 MUST 沿用全局设置。
阈值 MUST 满足 `0 < medium < high < 1`，否则返回 THRESHOLD_INVALID。

#### Scenario: 配置阈值后重分级
- **WHEN** 用户把某仓库阈值改为 `high=0.5, medium=0.3`
- **THEN** 该仓库已有预测按新阈值重算风险等级，0.6 的概率从 MEDIUM 变为 HIGH

#### Scenario: 阈值顺序非法
- **WHEN** 请求里的 medium 大于等于 high
- **THEN** 系统返回 THRESHOLD_INVALID，不修改任何数据

#### Scenario: 未配置阈值
- **WHEN** 仓库没有配置阈值
- **THEN** 响应返回全局默认值（0.7 / 0.3），预测按默认值分级

#### Scenario: 仓库不存在
- **WHEN** 对不存在的仓库配置阈值
- **THEN** 系统返回 REPOSITORY_NOT_FOUND
