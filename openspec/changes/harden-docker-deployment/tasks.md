## 1. Compose 配置

- [x] 1.1 新增共享模型卷 `models_data`，backend 与 worker 挂载到 `/data/models`
- [x] 1.2 backend/worker 显式设置 `JIT_MODELS_DIR=/data/models`
- [x] 1.3 backend 增加健康检查；worker 依赖 backend healthy，启动命令不再执行迁移
- [x] 1.4 worker 透传代理变量与 `HF_ENDPOINT`，增加 `host.docker.internal` 映射
- [x] 1.5 frontend 依赖 backend healthy

## 2. 配置与文档

- [x] 2.1 `.env.example` 补充容器内代理、HF 镜像、模型目录说明
- [x] 2.2 新增 `docs/Docker部署.md`（安装、配置、启动、验证、排错）

## 3. 验证

- [x] 3.1 `docker compose config` 能解析（无 Docker 环境时用 YAML 解析 + 人工检查代替）
- [x] 3.2 `openspec validate --all --strict` 通过
- [ ] 3.3 有 Docker 的机器上 `docker compose up -d --build` 后四个容器 healthy，页面可登录（待安装 Docker Desktop 后执行）
- [ ] 3.4 训练出的模型在 backend/worker 两个容器内均可见（`/data/models` 共享）（待 Docker 环境执行）
