## Why

项目已完成《产品需求文档》与《产品设计文档》，但 `openspec/specs/` 仍为空——系统「必须做什么」只存在于叙述性文档里，无法被 `openspec validate` 校验，也不能直接作为实现与测试的依据。课程明确要求 Sprint 0 交付「OpenSpec 初始化，包含 proposal、核心能力规格、任务清单」，且要求此后所有需求变更先改规范再改代码。现在建立核心能力规格基线，Sprint 1 起才能按 propose → apply → archive 演进，避免后续「先改代码后补规范」。

## What Changes

- 为 6 个核心能力域建立初始规格（`Requirement` + `Scenario`），把 30 条用户故事中的可观测行为固化为可验收断言。
- 把 3 项非功能需求（性能、易用性、可靠性）落成带 WHEN/THEN 的可验证断言，并入相应能力域。
- 明确离线分析与在线服务的边界：以数据库为唯一交界面，在线只读、离线只写。
- 本变更只产出规划与规格产物，不涉及任何代码改动（当前仓库尚无后端/前端代码）。

## Capabilities

### New Capabilities
- `repository-analysis`: Git 仓库接入、提交历史解析、提交数上限保护、SZZ 缺陷标注与幂等持久化
- `feature-engineering`: Kamei 14 维代码变更度量元计算、样本与标签组装、按时间顺序切分数据集
- `model-training`: 经典机器学习与深度学习共 8 种模型的训练、effort-unaware / effort-aware 两类评估指标、最优模型登记
- `prediction-explanation`: 缺陷概率与风险等级输出、top 风险因素归因与自然语言说明
- `web-console`: 风险提交列表、提交详情与特征明细、缺陷引入趋势看板，以及相应接口
- `delivery-engineering`: 规范与 CI 门禁、容器化一键部署、非功能需求的验证证据

### Modified Capabilities
- 无（项目尚无既有规格）

## Impact

- 新增 `openspec/specs/` 下 6 个能力规格文件；归档本变更后成为后续所有变更的比对基线。
- 后续 Sprint 1-3 的实现、测试用例与验收均以本规格为准；`docs/` 下的两份文档作为对外交付视图，需与本规格保持口径一致。
- 不影响的既有系统（当前无代码、无接口、无数据库实例）。
- 依赖现有事实来源：`openspec/config.yaml`、`docs/产品需求文档.docx`、`docs/产品设计文档.docx`、`docs/diagrams/`。
