# 即时软件缺陷预测系统（JIT Defect Prediction System）

> 2026-2027-1《软件开发与测试综合实训》课程项目 · 采用 Scrum + 规范驱动开发（OpenSpec）

## 项目简介

即时软件缺陷预测（Just-in-Time Defect Prediction，JIT）在**每次代码提交（commit）**的粒度上预测该提交是否会引入缺陷。
与传统「按模块 / 文件粒度」的预测方式不同，JIT 能在缺陷真正进入主干前发出预警，指导代码评审人员优先审查高风险提交，把质量保障左移。

本系统从真实开源仓库（ActiveMQ、Lucene、Hadoop 等 Java 项目）挖掘历史数据，训练机器学习模型，并对外提供在线预测服务与可视化前端。

参考文献：Yasutaka Kamei, Emad Shihab, Bram Adams, Ahmed E. Hassan, et al. *A Large-Scale Empirical Study of Just-in-Time Quality Assurance*, IEEE TSE, 39(6): 757-773, 2013.

## 核心功能模块

| # | 模块 | 主要内容 |
|---|------|---------|
| 1 | 数据采集与仓库解析 | Git 仓库克隆与解析、缺陷提交识别、SZZ 算法实现、数据持久化 |
| 2 | 特征工程与样本构建 | Kamei 14 维代码变更度量元、代码语义特征提取（可选）、样本构造 |
| 3 | 模型训练与评估 | ≥2 类（经典机器学习 + 深度学习）共 ≥8 种模型；effort-aware / effort-unaware 评估指标；训练集与测试集划分 |
| 4 | 预测与解释 | 缺陷概率输出、缺陷归因与可解释性 |
| 5 | 可视化前端 | 风险提交列表、缺陷引入趋势看板等 |
| 6 | 工程化 | Git 分支规范 + 代码评审、CI/CD 流水线、插件化扩展 |

## 技术选型

> 状态：**待团队评审确认**（Sprint 0）

| 层次 | 候选方案 | 用途 |
|------|---------|------|
| 数据挖掘 / 算法 | Python 3.11+、pandas、PyDriller、GitPython、scikit-learn、PyTorch | 仓库解析、SZZ、特征工程、模型训练与评估 |
| 后端服务 | FastAPI + SQLAlchemy + PostgreSQL / SQLite | 预测与查询 REST API |
| 前端 | React + TypeScript + Vite + ECharts / Ant Design | 风险列表与趋势看板 |
| 部署 / 工程化 | Docker Compose、GitHub Actions | 容器化部署与 CI/CD |

## 目录结构

```
.
├── AGENTS.md                 # AI 协作约定（供编码助手读取）
├── README.md
├── docs/                     # 需求文档、设计文档、用户手册
├── openspec/                 # OpenSpec 工作区
│   ├── config.yaml           # 项目上下文与产物规则
│   ├── specs/                # 当前规范（唯一事实来源）
│   └── changes/              # 变更提案：proposal / specs delta / design / tasks
├── .opencode/                # OpenCode 斜杠命令与技能（openspec init 生成）
├── backend/                  # 后端与算法（待创建）
├── frontend/                 # 可视化前端（待创建）
└── data/                     # 本地数据与模型产物（不入库）
```

## 开发流程

### Scrum 节奏

| 阶段 | 时间 | 目标 |
|------|------|------|
| Sprint 0：需求分析与产品设计 | 第 1-3 周 | 明确痛点、用户、MVP 与首轮范围，建立工程基线 |
| Sprint 1：首个 MVP | 第 4-6 周 | 跑通首条核心用户链路 |
| Sprint 2：核心功能与集成 | 第 7-9 周 | 扩展核心能力，打通模块协作 |
| Sprint 3：测试与验证 | 第 10-14 周 | 修复关键缺陷，达到可发布状态 |
| Final Release | 第 15-16 周 | 系统验收与展示答辩 |

每个 Sprint 结束都必须交付**可演示、可运行**的产品增量。

### 规范驱动开发（OpenSpec）

```bash
openspec list                    # 列出变更 / 规范
openspec show <change>           # 查看变更详情
openspec validate <change>       # 校验规范结构
openspec archive <change> --yes  # 归档完成的变更并更新 specs/
```

在 AI 编码助手中使用斜杠命令：`/opsx-propose` → `/opsx-apply` → `/opsx-archive`。

**铁律：需求变更必须先改规范，再改代码。禁止只改代码而不更新 OpenSpec。**

### Git 协作规范

- `main` 为受保护分支，**禁止直接推送**，一律通过 Pull Request 合并。
- 分支命名：`feat/<change-name>`、`fix/<issue>-<desc>`、`docs/<desc>`、`chore/<desc>`、`test/<desc>`。
- 提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/)：`feat: ...`、`fix: ...`、`docs: ...`、`test: ...`、`chore: ...`。
- **一个 OpenSpec change = 一个分支 + 一个 PR**；合并前须至少 1 位非作者成员审阅。
- 缺陷使用 GitHub Issues 管理，需记录现象、复现条件、优先级、处理状态与关联提交。

## 团队

| 角色 | 姓名 | 职责 |
|------|------|------|
| 组长 / PO / Scrum Master | 待填写 | 任务分配、组织协调、需求优先级 |
| 成员 | 待填写 | 前端 / 后端 / 算法 / 测试 / 文档 |

## 文档索引

- `docs/产品需求文档.docx` —— 需求文档（Sprint 0 起持续更新）
- `docs/产品设计文档.docx` —— 设计文档（架构、模块、API、ER 图、详细设计）
- `openspec/specs/` —— 当前生效的系统规范
- `openspec/changes/` —— 需求变更提案与实现任务清单
