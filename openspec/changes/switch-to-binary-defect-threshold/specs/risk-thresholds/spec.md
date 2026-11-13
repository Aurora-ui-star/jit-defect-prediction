## REMOVED Requirements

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

## ADDED Requirements

### Requirement: 仓库级缺陷阈值

系统 SHALL 允许按仓库配置单一缺陷阈值 `defect_threshold`，全局默认值为 0.5；仓库未配置时 MUST 沿用全局默认值。
阈值 MUST 满足 `0 < threshold < 1`，否则返回 THRESHOLD_INVALID 且不修改任何数据。
预测概率大于等于该阈值时 MUST 判为有缺陷（HIGH），小于该阈值时 MUST 判为无缺陷（LOW）；系统 MUST NOT 再按两个阈值划分出「中风险」。
配置变更后 MUST 立即按新阈值重算该仓库已有预测的风险等级。

#### Scenario: 配置阈值后重分级
- **WHEN** 用户把某仓库阈值改为 0.5，该仓库存在概率为 0.42 与 0.6 的两条预测
- **THEN** 系统按 0.5 重算等级，0.42 的提交变为无缺陷（LOW），0.6 的提交仍为有缺陷（HIGH）

#### Scenario: 阈值越界
- **WHEN** 请求里的阈值为 0、1 或负数
- **THEN** 系统返回 THRESHOLD_INVALID，不修改任何数据

#### Scenario: 未配置阈值
- **WHEN** 仓库没有配置阈值
- **THEN** 响应返回全局默认值 0.5，该仓库预测按 0.5 分级

#### Scenario: 仓库不存在
- **WHEN** 对不存在的仓库配置阈值
- **THEN** 系统返回 REPOSITORY_NOT_FOUND
