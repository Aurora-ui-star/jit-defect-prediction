# backend —— 后端服务与离线分析

即时软件缺陷预测系统的后端。技术栈与分层见《产品设计文档》「四、概要设计」。

## 目录结构

```
backend/
├── app/
│   ├── main.py                 # FastAPI 应用入口（统一响应、异常处理、CORS）
│   ├── core/
│   │   ├── config.py           # 配置（环境变量前缀 JIT_，支持 .env）
│   │   └── errors.py           # 全局错误码与统一响应信封
│   ├── db/
│   │   ├── base.py             # 声明式基类、跨库整数类型
│   │   └── session.py          # 引擎与会话（MySQL / SQLite 内存库）
│   ├── models/                 # 5 张表的 ORM 模型
│   └── api/v1/                 # REST 接口（按 API 清单逐步挂载）
├── alembic/                    # 数据库迁移
├── tests/                      # 单元测试（SQLite 内存库）
├── alembic.ini
└── pyproject.toml
```

## 本地开发

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -e ".[dev]"           # 需要机器学习依赖时再加 ".[ml]"
```

## 常用命令

```bash
ruff check . && ruff format --check .    # 静态检查与格式校验
pytest -q                                # 运行单元测试
alembic upgrade head                      # 应用数据库迁移
uvicorn app.main:app --reload --port 8000 # 启动开发服务器
```

默认使用 SQLite 内存库，开箱即可运行与测试；连接 MySQL 时通过环境变量
`JIT_DATABASE_URL`（见仓库根目录 `.env.example`）指定。

## 依赖分组

- 基础依赖：Web 框架、ORM、迁移、仓库解析（`PyDriller`）
- `.[dev]`：测试与静态检查（`pytest`、`ruff`）
- `.[ml]`：模型训练与代码语义特征（`scikit-learn`、`xgboost`、`shap`、`torch`、`transformers`）

## 代码预训练模型（深层语义特征）

深度语义特征依赖代码预训练模型（如 CodeBERT）。国内网络下 `huggingface.co`
常不可达（本机 hosts 甚至将其指向 `127.0.0.1`），因此统一使用国内镜像：

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"      # huggingface_hub 读取的是环境变量
python -c "from huggingface_hub import hf_hub_download; hf_hub_download('microsoft/codebert-base','config.json')"
```

模型权重体积较大（数百 MB 起），且**禁止入库**（`.gitignore` 已忽略 `*.safetensors`
与 HF 缓存目录），首次运行由脚本自动下载到用户缓存目录。

## 接口

- `GET /api/v1/health` —— 健康检查，返回服务与数据库状态

其余接口（API-01 ~ API-06）按《产品设计文档》「3. API 清单」与 OpenSpec 任务清单逐步实现。
