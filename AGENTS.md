# AGENTS.md

本文件为本仓库的 AI 编码助手提供项目上下文与强制约束。开始任何修改前，请先完整阅读本文件。

## 项目概述

**即时软件缺陷预测系统（JIT Defect Prediction）**：在每次 Git commit 的粒度上预测该提交是否引入缺陷。
课程项目，采用 Scrum 迭代开发，并以 **OpenSpec 规范驱动开发（SDD）** 管理所有需求变更。

详见 `README.md`；需求与设计分别见 `docs/产品需求文档.docx`、`docs/产品设计文档.docx`。

## 上下文加载顺序

1. `AGENTS.md`（本文件）
2. `README.md`
3. `openspec/specs/` —— 当前生效规范，**唯一事实来源（Single Source of Truth）**
4. `openspec/changes/` —— 进行中的变更提案
5. `openspec/config.yaml` —— 项目上下文与产物规则

## 技术栈（Sprint 0 已确认）

- **算法 / 数据**：Python 3.11+、pandas、PyDriller / GitPython、scikit-learn、PyTorch、transformers（代码预训练模型，用于深层语义特征）
- **后端**：FastAPI、SQLAlchemy + Alembic、MySQL 8（utf8mb4；单元测试使用 SQLite 内存库）
- **前端**：React + TypeScript + Vite、ECharts / Ant Design
- **工程化**：Docker Compose、GitHub Actions

## 常用命令

```bash
# OpenSpec
openspec list                     # 列出变更 / 规范
openspec show <change>            # 查看变更
openspec validate <change>        # 校验规范结构
openspec archive <change> --yes   # 归档变更并更新 specs/

# 后端（在 backend/ 下，先激活 .venv）
pytest
ruff check . && ruff format .

# 前端（在 frontend/ 下）
npm run dev
npm run lint
npm run test
```

## 开发流程（强制）

1. **任何需求变更都必须先走 OpenSpec 流程**，禁止先改代码后补规范。
   - 起草：`/opsx-propose "<想法>"` 或 `openspec new change <kebab-case-name>`
   - 实现：`/opsx-apply`
   - 归档：`/opsx-archive`（归档后 `openspec/specs/` 必须与产品实际行为一致）
2. 规范的写法：需求用 `### Requirement:` + `SHALL` / `MUST` 断言；验收标准用 `#### Scenario:` + `WHEN` / `THEN`。
3. 分支模型为三层：功能分支 → `dev`（集成分支）→ `main`（稳定分支）。**禁止直接推送 `main` 与 `dev`**，一律通过 PR；一个 change 对应一组 PR（一个任务一个 PR，都指向同一 change），合并前至少 1 位非作者成员审阅。本仓库为免费私有仓库，GitHub 分支保护不可用，上述约定靠人工遵守。
4. 任务的完成不等于功能合格，必须有实际运行或测试证据支撑。

## 编码规范

- 文档、注释、提交信息使用中文；OpenSpec 的结构化标题与 `SHALL` / `MUST` 关键字保持英文。
- Python：遵循 PEP 8，使用 `ruff` 格式化与静态检查，公开函数需类型注解。
- TypeScript：ESLint + Prettier，禁止 `any` 滥用。
- 核心算法（SZZ、Kamei 14 维度量元计算、代码深层语义特征提取）需写明设计依据与参考文献。
- 特征集分两类（`kamei14` 与 `kamei14+semantic`），模型与特征集是两个正交维度：新增模型时必须同时在两类特征集上评估。
- 新增功能必须同时补充测试，覆盖正常、边界与异常输入。

## 禁止事项

- **禁止直接向 `main` 推送**，一律通过 PR。
- **禁止提交**大规模原始数据集（含公开缺陷数据集原始文件）、模型权重（`*.pkl` / `*.pt` / `*.h5` / `*.onnx` / `*.safetensors`）、预训练模型缓存、`.env` 与任何密钥。
- 禁止为了通过测试而删除或跳过已有测试。
- 禁止在未更新 OpenSpec 规范的情况下修改已实现的行为。
