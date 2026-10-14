# 更新日志

本项目遵循[语义化版本](https://semver.org/lang/zh-CN/)，并在**每个 Sprint 结束时打 tag**，
作为「每个 Sprint 交付可演示、可运行增量」的验收证据。

## 版本与 tag 规范

| tag | 含义 | 对应阶段 |
|-----|------|---------|
| `v0.0.1` | 工程基线（仓库 + OpenSpec + 治理） | Sprint 0 启动 |
| `sprint-0` | Sprint 0 交付（需求与设计定稿） | 第 1-3 周 |
| `v0.1.0` | MVP 首个可用版本 | Sprint 1（第 4-6 周） |
| `v0.2.0` | 核心功能与集成完成 | Sprint 2（第 7-9 周） |
| `v1.0.0` | 可发布版本 | Sprint 3（第 10-14 周） |
| `v1.0.0-final` | 验收答辩版本 | Final Release（第 15-16 周） |

打 tag 的约定：

1. `openspec validate --all --strict` 必须通过；
2. `openspec/specs/` 必须与产品实际行为一致；
3. 本次 tag 周期内归档的 OpenSpec change 需在 Release 说明中列出；
4. Release Notes 由 GitHub 依据 `.github/release.yml` 按 PR 标签自动分类生成。

## [Unreleased]

### 变更

- 依据《项目要求》（2026/10/12 更新）与两份文档 v0.2，范围扩展四项：公开缺陷数据集接入、缺陷类型标注、代码深层语义特征提取、样本集与风险清单导出。
- 数据库由 5 张表扩展为 6 张（新增 `dataset`）；`commit` 增 `defect_type`，`feature_vector` 增 `feature_set` 与 `semantic_vector`；REST 接口由 6 个扩展为 8 个。
- 语义特征与 Kamei 14 维拼接后建模，形成「仅专家特征」与「专家 + 语义」两类特征集的对照实验；新增 `transformers` 依赖。
- 同步更新 OpenSpec 规范（`establish-jit-core-specs`）的 proposal / design / tasks 与 4 个能力规格。
- 重新界定 NF-1 性能口径：语义特征提取不计入 10 分钟时限，单独计时。
- 错误码表扩充至 15 条（新增 API-07/08 使用的 5 个错误码），并同步到 `backend/app/core/errors.py`。
- **移除《用户故事与验收标准》文档**：验收标准统一以 OpenSpec 规格中的 `#### Scenario` 为唯一来源，避免多处维护口径不一致。

### 计划中

- Sprint 0：Epic / Feature / User Story 范围定义（≥20 条用户故事）
- Sprint 0：产品需求文档与产品设计文档定稿
- Sprint 0：项目脚手架（backend / frontend）与技术预研 spike（SZZ + Kamei 14 维）

## [v0.0.1] - 2026-09-17

工程基线：仓库初始化、OpenSpec 规范驱动开发工作流、文档模板与仓库治理。

### 新增

- 仓库与工程基线：`README.md`、`AGENTS.md`、`.gitignore`、`.gitattributes`
- 引入 OpenSpec（规范驱动开发，SDD）工作流：`openspec/config.yaml`、`openspec/specs/`、`openspec/changes/`
- OpenCode 斜杠命令与技能：`.opencode/commands/opsx-*`、`.opencode/skills/openspec-*`
- 文档模板：`docs/产品需求文档.docx`、`docs/产品设计文档.docx`、`docs/用户故事与验收标准.docx`
- 仓库治理：PR 模板、Issue 模板（缺陷 / 需求）、标签体系、CODEOWNERS、CI 门禁、Release Notes 配置
- 团队信息与角色登记（组长：吴琦）
