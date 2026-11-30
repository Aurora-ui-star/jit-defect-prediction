## Context

- 四个服务：`mysql`、`backend`（FastAPI，可选 ML 依赖）、`worker`（离线分析，含 ML 依赖）、`frontend`（nginx）
- 模型产物默认路径由 `Path(__file__).resolve().parents[3] / "data/models"` 决定：
  容器内代码位于 `/app/app/...`，因此解析为 `/data/models`；可用 `JIT_MODELS_DIR` 覆盖
- worker 克隆仓库走 `git clone`，代理由 `ingest._git_proxy_args()` 读取环境变量
- 前端 nginx 把 `/api/` 反代到 `backend:8000`

## Decisions

### D1：模型产物用命名卷共享，不用 bind mount

选择 `models_data` 命名卷挂到 `/data/models`，backend 与 worker 共用。避免 Windows 宿主机路径权限问题，
也避免 `.pkl` 被误提交进仓库。卷名固定，`docker compose down`（不加 `-v`）不会丢模型。

### D2：迁移只由 backend 执行，worker 等 backend 健康后再启动

backend 的 `CMD` 已包含 `alembic upgrade head`；worker 启动命令去掉迁移，改为
`depends_on: backend: condition: service_healthy`。健康检查用 Python 标准库访问 `/api/v1/health`，
不额外装 curl。

### D3：代理通过环境变量透传，不在镜像里写死

`.env` 中设置 `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY`，compose 透传给 worker；同时给 worker 加
`extra_hosts: host.docker.internal:host-gateway`，Windows/macOS 的 Docker Desktop 可直接用
`http://host.docker.internal:7897`。未设置时为空，行为与现在一致（直连）。

若宿主机代理未开启「允许局域网连接」，容器仍不可达；此时改用 `JIT_GIT_MIRROR_PREFIX` 镜像前缀。

### D4：不把 `.env` 提交进仓库

`.env.example` 只放模板；`JIT_SECRET_KEY` 仍由 compose 的 `:?` 语法强制必填。

## Risks

- `python:3.12-slim` 镜像里 `python -c urllib` 健康检查不依赖额外包，但 backend 启动慢（装 ML 依赖后首次启动）
  需要 `start_period` 足够长；设为 60s。
- 代理变量若指向错误地址，worker 克隆会一直失败；文档中给出排错步骤。
