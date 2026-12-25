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
| 1 | 数据采集与仓库解析 | Git 仓库克隆与解析、公开缺陷数据集导入与质量校验、缺陷提交识别、SZZ 算法与缺陷类型标注、数据持久化 |
| 2 | 特征工程与样本构建 | Kamei 14 维代码变更度量元、代码深层语义特征（预训练模型）、两类特征集、样本构造与导出 |
| 3 | 模型训练与评估 | ≥2 类（经典机器学习 + 深度学习）共 ≥8 种模型；两类特征集对照实验；effort-aware / effort-unaware 评估指标；训练集与测试集划分 |
| 4 | 预测与解释 | 缺陷概率与风险等级、缺陷归因与可解释性、缺陷修复建议 |
| 5 | 可视化前端 | 风险提交列表、提交详情、可疑代码行定位、缺陷引入趋势看板、按模块的风险分布、风险清单导出 |
| 6 | 工程化 | Git 分支规范 + 代码评审、CI/CD 流水线、容器化部署 |

## 技术选型

> 状态：**已于 Sprint 0 确认**

| 层次 | 方案 | 用途 |
|------|------|------|
| 数据挖掘 / 算法 | Python 3.11+、pandas、PyDriller、GitPython、scikit-learn、PyTorch、transformers（代码预训练模型） | 仓库解析、SZZ、专家与语义特征、模型训练与评估 |
| 后端服务 | FastAPI + SQLAlchemy + Alembic、MySQL 8（utf8mb4；单元测试用 SQLite 内存库） | 预测与查询 REST API |
| 前端 | React + TypeScript + Vite（ECharts / Ant Design 计划于 Sprint 2 引入） | 风险列表与趋势看板 |
| 部署 / 工程化 | Docker Compose、GitHub Actions | 容器化部署与 CI/CD |

## 目录结构

```
.
├── AGENTS.md                 # AI 协作约定（供编码助手读取）
├── README.md
├── CHANGELOG.md              # 版本与 tag 规范、各版本变更记录
├── docs/                     # 需求文档、设计文档、新人上手指南
├── openspec/                 # OpenSpec 工作区
│   ├── config.yaml           # 项目上下文与产物规则
│   ├── specs/                # 当前生效规范（唯一事实来源；随 change 归档逐块生长）
│   └── changes/              # 变更提案：proposal / specs delta / design / tasks
├── .opencode/                # OpenCode 斜杠命令与技能（openspec init 生成）
├── .github/                  # 仓库治理
│   ├── workflows/ci.yml      # CI 门禁：openspec validate + ruff/pytest + 前端 lint/test
│   ├── ISSUE_TEMPLATE/       # 缺陷 / 需求 Issue 表单
│   ├── pull_request_template.md
│   ├── CODEOWNERS            # 按目录分配审阅责任（组员账号就位后启用）
│   ├── labels.yml            # 标签体系声明
│   └── release.yml           # Release Notes 分类规则
├── backend/                  # 后端服务与离线分析（FastAPI + SQLAlchemy + Alembic）
│   ├── app/                  # core 配置与错误码 / db / models / repositories / api
│   ├── alembic/              # 数据库迁移
│   ├── tests/                # 集成 / 接口测试（SQLite 内存库）
│   └── pyproject.toml
├── unit_test/                # 单元测试交付物（测试代码、覆盖率报告、提示词归档）
├── frontend/                 # 可视化前端（React + TypeScript + Vite）
│   ├── src/                  # api 客户端 / utils / 页面
│   └── package.json
├── docker-compose.yml        # 一键启动 MySQL + 后端 + 前端
├── .env.example              # 环境变量样例（数据库、后端、前端）
└── data/                     # 本地数据与模型产物（运行时生成，不入库）
```

## 快速开始

> **新成员请先读 [`docs/ONBOARDING.md`](docs/ONBOARDING.md)**——里面有分工、分线路的依赖、MySQL 建库、`.env` 模板与分支/PR 操作流程。

```bash
# 后端（默认 SQLite 内存库，零依赖即可运行与测试）
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest -q
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend
npm install
npm run lint && npm run test -- --run
npm run dev                 # https://localhost:5173，/api 已代理到 8000（本地自签证书）

# 容器化一键启动（需 Docker）
copy .env.example .env
docker compose up -d --build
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

各 Sprint 对应的 OpenSpec change：

| Sprint | 对应 change |
|--------|-------------|
| Sprint 0 | `establish-jit-core-specs`（工程基线 + 数据层 + `delivery-engineering` 规格） |
| Sprint 1（MVP） | `add-repo-ingestion`、`add-kamei-features`、`add-baseline-prediction`、`add-risk-explanation`、`add-risk-console` |
| Sprint 2（核心功能与集成） | `add-szz-labeling`、`add-semantic-features`、`add-model-suite`、`add-sample-export`、`add-incremental-and-comparison`、`add-defect-dashboard` |
| Sprint 3（测试与验证） | `harden-delivery-and-performance`、`add-defect-localization`、`add-fix-suggestion` |
| Final Release | 归档全部 change，`dev` → `main` 并打 tag |

> 每个 change 的规格 delta 由**首次实现它的那个 change** 携带，归档后并入 `openspec/specs/`，逐块生长。
>
> **归档顺序约束（全局，跨 Sprint 同样成立）**：先归档「**引入某能力域**」的 change，再归档「**向它追加需求**」的 change——顺序反了，追加的 delta 会落到不存在的能力上，主规格会缺失 `## Purpose`（官方塞 `TBD` 占位），`openspec validate --all --strict` 直接报错、CI 变红。
>
> 本项目的「能力域引入 → 追加」关系（**左边必须先归档**）：
>
> | 能力域 | 引入 | 追加 |
> |---|---|---|
> | `repository-analysis` | `add-repo-ingestion`(S1) | `add-szz-labeling`(S2)、`harden-delivery-and-performance`(S3) |
> | `feature-engineering` | `add-kamei-features`(S1，已归档) | `add-szz-labeling`(S2)、`add-semantic-features`(S2)、`add-sample-export`(S2) |
> | `prediction-explanation` | `add-baseline-prediction`(S1) | `add-risk-explanation`(S1)、`add-fix-suggestion`(S3) |
> | `model-training` | `add-model-suite`(S2) | `add-incremental-and-comparison`(S2) |
> | `web-console` | `add-risk-console`(S1) | `add-defect-dashboard`(S2)、`add-defect-localization`(S3)、`harden-delivery-and-performance`(S3) |
> | `delivery-engineering` | `establish-jit-core-specs`(S0，已归档) | `harden-delivery-and-performance`(S3) |

### 规范驱动开发（OpenSpec）

```bash
openspec list                    # 列出变更 / 规范
openspec show <change>           # 查看变更详情
openspec validate <change>       # 校验规范结构
openspec archive <change> --yes  # 归档完成的变更并更新 specs/
```

在 AI 编码助手中使用斜杠命令：`/opsx-propose` → `/opsx-apply` → `/opsx-archive`。

**铁律：需求变更必须先改规范，再改代码。禁止只改代码而不更新 OpenSpec。**

### 分支模型（三层）

| 分支 | 定位 | 怎么往里合 |
|------|------|-----------|
| `main` | **稳定分支**：可演示、可发布，只接受来自 `dev` 的 PR | `dev` → `main`（PR） |
| `dev` | **集成分支**：日常开发先合到这里联调，允许暂时不稳定 | 功能分支 → `dev`（PR） |
| 功能分支 | **一个任务一条分支**，从 `dev` 拉出（如 `feature/repo-parsing`；个人长期分支如 `Qi`） | — |

流程固定为 **功能分支 → dev → main**，每一跳都走 PR，且合并前至少 1 位非作者成员审阅。

### Git 协作规范

- **禁止直接推送 `main` 与 `dev`**，一律通过 Pull Request 合并。
- 分支命名：`feature/<change-name>`、`fix/<issue>-<desc>`、`docs/<desc>`、`chore/<desc>`、`test/<desc>`；个人长期分支可自行命名（如 `Qi`），但只向 `dev` 提 PR。
- 提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/)：`feat: ...`、`fix: ...`、`docs: ...`、`test: ...`、`chore: ...`。
- **一个 OpenSpec change 对应一组 PR**：一个任务一个 PR，都指向同一 change；合并前须至少 1 位非作者成员审阅。
- 缺陷使用 GitHub Issues 管理，需记录现象、复现条件、优先级、处理状态与关联提交。

### 仓库治理

| 机制 | 位置 | 作用 |
|------|------|------|
| CI 门禁 | `.github/workflows/ci.yml` | 每次 push / PR 自动执行 `openspec validate --all --strict`、`ruff` + `pytest`、前端 `lint` + `test`。后端 / 前端工程初始化前自动跳过对应作业 |
| PR 模板 | `.github/pull_request_template.md` | 强制填写关联 change、影响范围与**验证证据** |
| Issue 表单 | `.github/ISSUE_TEMPLATE/` | 缺陷须含现象、复现条件、期望/实际、优先级、关联提交/change；需求须含 WHEN/THEN 验收标准 |
| 标签体系 | `.github/labels.yml` | `type/*`、`priority/*`、`sprint/*`、`module/*`、`status/*`，把任务关联到 Sprint 与模块 |
| CODEOWNERS | `.github/CODEOWNERS` | 按目录指定审阅人（组员账号就位后取消注释启用） |
| 分支保护 | GitHub Settings → Rules | **本仓库为免费私有仓库，GitHub 不提供该功能**（实测返回 403），改用约定替代：只向 `dev` 提 PR、禁止直推 `main`/`dev`、合并前 1 人审阅、本地先跑通 CI 等价命令 |

> CI 的 `openspec validate` 是硬性门禁：规范结构不合格的 PR 不允许合并。

### 版本与发布

- 每个 Sprint 结束打 tag（`sprint-0`、`v0.1.0`、`v0.2.0`、`v1.0.0`），作为交付增量的证据。
- 打 tag 前须保证 `openspec validate --all --strict` 通过，且 `openspec/specs/` 与产品实际行为一致。
- Release Notes 由 GitHub 按 `.github/release.yml` 依据 PR 标签自动分类生成。
- 详见 `CHANGELOG.md`。

## 团队

| 姓名 | 角色 | 主责工作线 |
|------|------|-----------|
| 吴琦 | 组长 | 特征工程 · 缺陷标注：SZZ 缺陷标注与缺陷类型、Kamei 14 维特征、代码深层语义特征、样本构建与切分 |
| 苏雪燕 | 成员 | 后端 · 工程化：FastAPI 服务层、13 张表与迁移、46 个接口操作（43 条路径）、仓库接入与提交解析、公开数据集导入、样本集与风险清单导出、Docker 与 CI |
| 云泓宇 | 成员 | 模型训练 · 预测解释：8 种模型、Effort-aware 与 Effort-unaware 指标、SHAP 归因、风险等级与风险理由文本 |
| 韦东川 | 成员 | 可视化前端：仓库管理 / 风险列表 / 提交详情 / 趋势看板、趋势图与贡献图（ECharts，Sprint 2 引入）、筛选分页、按模块风险分布、行级可疑代码定位、修复建议展示、集成测试 |

> 各组员上手步骤见 `docs/ONBOARDING.md`；组长兼任任务分配与对外汇报，PO / Scrum Master 角色归属与组名待确认。

## 文档索引

- `docs/产品需求文档.docx` —— 需求文档（Sprint 0 起持续更新）
- `docs/产品设计文档.docx` —— 设计文档（架构、模块、API、ER 图、详细设计）
- `docs/ONBOARDING.md` —— 新人上手指南（分工、环境、分支与 PR 流程）
- `docs/README.md` —— 文档目录说明
- `CHANGELOG.md` —— 版本与 tag 规范
- `openspec/specs/` —— 当前生效的系统规范（随 change 归档逐块生长）
- `openspec/changes/` —— 需求变更提案与实现任务清单
