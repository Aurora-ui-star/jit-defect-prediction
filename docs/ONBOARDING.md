# 新人上手指南（ONBOARDING）

面向本项目的 4 名成员。照着本文从上往下做，就能把环境配好并开始开发。
**如果某一步卡住，先看最后一节「常见坑」。**

---

## 0. 分工与你会用到的目录

| 成员 | 主责工作线 | 归属 change（任务清单在各自 change 的 `tasks.md`） | 主要改动目录 |
|---|---|---|---|
| 苏雪燕 | 后端 · 工程化 | `add-repo-ingestion`、`add-szz-labeling`（数据集导入 `3.9`、`7.8`）、`add-sample-export`、`add-risk-console`（接口 `7.3`/`7.4`）、`harden-delivery-and-performance` | `backend/app/api/`、`backend/app/models/`、`backend/app/repositories/`、`backend/alembic/`、`backend/app/core/`、`docker-compose.yml`、`.github/` |
| 吴琦（组长） | 特征工程 · 缺陷标注 | `add-kamei-features`、`add-szz-labeling`（SZZ `3.6`/`3.7`/`3.10`、样本组装与切分 `4.4~4.6`）、`add-semantic-features` | `backend/app/offline/`（见 §4.2） |
| 云泓宇 | 模型训练 · 预测解释 | `add-baseline-prediction`、`add-model-suite`、`add-risk-explanation`、`add-incremental-and-comparison` | `backend/app/offline/` |
| 韦东川 | 可视化前端 | `add-risk-console`、`add-defect-dashboard`、`add-incremental-and-comparison`（`8.8`） | `frontend/src/` |

> 你的任务清单在**你归属的那个 change** 的 `tasks.md` 里，行为契约在同目录的 `specs/`。做任务时把 `- [ ]` 改成 `- [x]`；change 归档后并入 `openspec/specs/`。

---

## 1. 一次性准备

- Python **3.11+**（建议 3.13）
- Node.js **20+**（建议 24）
- MySQL **8**（可选；不装也能开发，见 §3.3）
- Git，以及 GitHub 账号（**用自己的账号、自己的邮箱**，见 §5.3）

---

## 2. 克隆与分支

```bash
git clone https://github.com/Aurora-ui-star/jit-defect-prediction.git
cd jit-defect-prediction

# 永远从最新的 dev 拉分支，不要在旧分支上继续开发
git switch dev
git pull
git switch -c feature/<你的任务名>        # 例如 feature/repo-parsing
```

> 分支模型：`功能分支 → dev → main`。**禁止直接 push `main` 与 `dev`**，一律开 PR。

---

## 3. 配置环境

### 3.1 后端依赖（所有人，除非你只写前端）

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate                 # Windows
pip install -e ".[dev]"                # 基础 + 测试 + 静态检查
```

**如果你负责特征 / 模型（吴琦、云泓宇），还要装机器学习依赖**（几个 GB，耐心等）：

```bash
pip install -e ".[ml]"                 # scikit-learn / xgboost / shap / torch / transformers
```

### 3.2 前端依赖（韦东川）

```bash
cd frontend
npm install
```

**如果 npm install 很慢**（国内直连官方源容易卡）：

```bash
npm install --registry=https://registry.npmmirror.com
git checkout -- frontend/package-lock.json   # 别把镜像地址写回 lockfile
```

### 3.3 数据库

**默认走 SQLite，零配置即可跑通测试**，所以不装 MySQL 也能开发。但要注意：
**默认是内存库，进程一重启数据就没了**。做「仓库接入 → 解析 → 展示」这种联调时，建议换成持久化数据库。

- **方式 A（推荐联调时用）：本机 MySQL**
  ```sql
  CREATE DATABASE IF NOT EXISTS jit CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
  CREATE USER IF NOT EXISTS 'jit'@'localhost' IDENTIFIED BY 'jit_dev_pwd';
  GRANT ALL PRIVILEGES ON jit.* TO 'jit'@'localhost';
  FLUSH PRIVILEGES;
  ```
- **方式 B（最简单）：SQLite 文件库**，在 `backend/.env` 里把连接串换成
  `JIT_DATABASE_URL=sqlite+pysqlite:///./dev.db`，数据会持久化到 `backend/dev.db`。

### 3.4 后端配置文件 `backend/.env`

该文件**已被 `.gitignore` 忽略**，clone 下来是没有的，需要你自己建（内容按需二选一）：

```ini
# 走本机 MySQL
JIT_DATABASE_URL=mysql+pymysql://jit:jit_dev_pwd@127.0.0.1:3306/jit?charset=utf8mb4
JIT_DEBUG=false
JIT_HF_ENDPOINT=https://hf-mirror.com

# 或者走 SQLite 文件库（不用 MySQL）
# JIT_DATABASE_URL=sqlite+pysqlite:///./dev.db
```

> 不建这个文件也能跑（默认 SQLite 内存库），只是数据不持久化。

### 3.5 代码预训练模型（只有做语义特征的人需要）

国内网络下 `huggingface.co` 常不可达，**统一走国内镜像**：

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
python -c "from huggingface_hub import hf_hub_download; hf_hub_download('microsoft/codebert-base','config.json')"
```

模型权重体积大，**禁止入库**（`.gitignore` 已忽略缓存目录与 `*.safetensors`）。

---

## 4. 开始开发

### 4.1 常用命令

```bash
# 后端（在 backend/ 下，先激活 .venv）
ruff check . && ruff format --check .     # 静态检查与格式
pytest -q                                 # 单元测试
alembic upgrade head                      # 应用数据库迁移
uvicorn app.main:app --reload --port 8000 # 启动服务，浏览器打开 /docs

# 离线分析 worker（在另一个终端，同样在 backend/ 下）
# 联调「接入仓库 → 看到状态变成已完成」必须起它，否则状态会一直停在排队中。
# 注意：backend/.env 里的数据库必须是**文件型** SQLite 或 MySQL，
# 内存库在进程间不共享，worker 看不到接口写入的任务。
python -m app.offline.worker --interval 2
python -m app.offline.worker --once       # 只跑一轮，便于调试

# 前端（在 frontend/ 下）
npm run lint
npm run dev                               # http://localhost:5173（/api 已代理到 8000）
```

### 4.2 离线分析层（SZZ / 特征 / 模型）放在哪

目前仓库只有在线服务的代码骨架，**离线分析层（SZZ、14 维特征、语义特征、模型训练）还没有目录**。
约定：统一放 `backend/app/offline/`（例如 `offline/parsing.py`、`offline/szz.py`、`offline/features.py`、`offline/training.py`）。
**先做的人定好骨架，后来的人 `git pull` 复用，不要各建一套。**

每个功能的实现都走自己的 change：`/opsx-apply` 打开上表里你归属的 change → 做完勾 `tasks.md` → 提 PR 到 `dev` → 合并后 `/opsx-archive`。

---

## 5. 提交与合并

### 5.1 提交

```bash
git add <具体文件>          # 别用 git add -A，容易误提交
git commit -m "feat: 实现提交历史解析"
```

提交信息用 Conventional Commits：`feat: / fix: / docs: / test: / chore: / ci:`。

### 5.2 开 PR

```bash
git push -u origin feature/<你的任务名>
```

到 GitHub 开 PR，**base 选 `dev`**（不是 main）。PR 页面自动带模板，把「关联 change / 影响范围 / 验证方式」填上。
**合并前必须至少 1 位非作者成员点 Approve**。

### 5.3 用自己的身份提交（重要）

GitHub 按提交里的邮箱把提交归属到账号。**请配置成你自己的名字与 GitHub 注册邮箱**，否则老师在仓库里看不出谁做了什么：

```bash
git config --global user.name "你的名字"
git config --global user.email "你的GitHub注册邮箱"
```

---

## 6. 常见坑

| 现象 | 原因 / 解决 |
|---|---|
| `pytest` 报连不上数据库 | 你没建 `backend/.env`，但设了 `JIT_DATABASE_URL`。删掉该行即回落 SQLite |
| 重启服务后数据没了 | 默认 SQLite 是**内存库**，改用 MySQL 或 SQLite 文件库（§3.3） |
| `pip install` 卡住不动 | 网络问题。加国内镜像：`pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -e ".[ml]"` |
| `npm install` 卡住 | 用 `--registry=https://registry.npmmirror.com`（§3.2） |
| `huggingface.co` 连不上 | 本机 hosts 可能把它指向 `127.0.0.1`。用 `HF_ENDPOINT=https://hf-mirror.com`（§3.5） |
| `git push` 卡住或超时 | 网络/代理问题，找组长；不要在没网时反复重试 |
| CI 红了 | 在 PR 页面点进失败的作业看日志。本地先跑一遍 `ruff check . && ruff format --check . && pytest -q` 和 `npm run lint && npm run test -- --run` |
| 一开 PR 就一堆冲突 | 你从旧分支开发的。先把 `dev` 合进来：`git switch <你的分支> && git merge dev` |

---

## 7. 参考资料

| 文档 | 用途 |
|---|---|
| `openspec/specs/` | **当前生效的行为契约（唯一事实来源）**：随 change 归档逐块生成 |
| `openspec/changes/<你的 change>/specs/` | 本次变更的行为契约（delta）；归档后并入 `openspec/specs/` |
| `openspec/changes/<你的 change>/tasks.md` | 你的任务清单（做完勾 `- [x]`） |
| `README.md` 的「各 Sprint 对应的 OpenSpec change」 | 你该在哪个 Sprint 做哪个 change |
| `docs/产品需求文档.docx` | 需求背景、竞品、范围、非功能需求 |
| `docs/产品设计文档.docx` | 架构、13 张表、46 个接口操作（43 条路径，详见 docs/api/openapi.json）、14 维特征定义、8 种模型清单 |
| `README.md` | 分支模型、协作规范、目录结构 |
| `AGENTS.md` | AI 编码助手的项目约定（用 AI 写代码前先让它读这个） |
