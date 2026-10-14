## Why

项目已完成《产品需求文档》与《产品设计文档》，但 `openspec/specs/` 仍为空——系统「必须做什么」只存在于叙述性文档里，无法被 `openspec validate` 校验，也不能直接作为实现与测试的依据。课程明确要求 Sprint 0 交付「OpenSpec 初始化，包含 proposal、核心能力规格、任务清单」。

本变更是 **Sprint 0 的交付基线**：建立 OpenSpec 的产物骨架与「交付工程」能力规格，并完成工程脚手架与数据层。

系统其余五个能力域（仓库分析、特征工程、模型训练、预测解释、可视化前端）的规格遵循「**规格随交付生长**」原则——由各 Sprint 中**真正实现它的变更**携带 delta 引入，不在本变更中预先固化成一份大而全的规格。这样每个 Sprint 都有真实的规格增量，`openspec/specs/` 反映的是「已实现的行为」而不是「打算做的行为」。

## What Changes

- 建立 `delivery-engineering` 能力规格：规范结构门禁、质量门禁、非功能需求的验证证据。
- 建立目录骨架与工程脚手架：`backend/`（FastAPI 分层）、`frontend/`（Vite + React + TypeScript）、CI 三作业门禁、Alembic 迁移骨架。
- 完成数据层与领域模型：6 张表（含 `dataset`）与关键唯一约束、索引，以及 SQLAlchemy 模型与仓储层。
- **不在本期交付**：容器化一键部署（由 `harden-delivery-and-performance` 引入）、其余五个能力域的全部功能实现。

## Capabilities

### New Capabilities
- `delivery-engineering`: 规范结构门禁、质量门禁、非功能需求的验证证据要求

### Modified Capabilities
- 无（项目尚无既有规格）

## Impact

- 归档后 `openspec/specs/delivery-engineering/` 成为第一个生效的能力规格，后续 `add-*` 变更以它为比对基线。
- 数据库建立 6 张表与迁移 `0001` / `0002`，为后续所有能力域提供数据契约。
- REST 接口自此开始累积，接口实现分布在各 Sprint 变更中。
- 依赖现有事实来源：`openspec/config.yaml`、`docs/产品需求文档.docx`、`docs/产品设计文档.docx`。
