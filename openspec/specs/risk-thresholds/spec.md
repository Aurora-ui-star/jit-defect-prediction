# risk-thresholds Specification

## Purpose
规定二分类判定、按账号更新阈值和存量预测重分级。源自 switch-to-binary-defect-threshold 与 U27。无仓库持久化要求仍需核验。

## Requirements

### Requirement: 缺陷判定与重分级

系统 SHALL 使用单一缺陷阈值 `defect_threshold`，全局默认值为 0.5；仓库未配置时 MUST 沿用全局默认值。
阈值 MUST 满足 `0 < threshold < 1`，否则返回 THRESHOLD_INVALID 且不修改任何数据。
预测概率大于等于该阈值时 MUST 判为有缺陷（HIGH），小于该阈值时 MUST 判为无缺陷（LOW）；系统 MUST NOT 再按两个阈值划分出「中风险」。
配置变更后 MUST 立即按新阈值重算作用域内全部仓库的已有预测的风险等级。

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

### Requirement: 阈值作用范围

系统 SHALL 在启用租户隔离时将阈值同步到当前用户的仓库，不能修改其他账号拥有的仓库。

#### Scenario: 两个账号分别维护仓库
- **WHEN** 账号 A 从自己的仓库保存 0.7，账号 B 的阈值为 0.5
- **THEN** A 的各仓库按 0.7 重分级，B 的仓库仍按 0.5 判定
