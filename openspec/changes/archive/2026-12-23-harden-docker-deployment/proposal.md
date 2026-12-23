## Why

当前 `docker compose up` 能起四个服务，但离「交给别人一键部署」还差三件事：

1. **模型产物不共享**：backend 在线训练把 `.pkl` 写进容器内 `/data/models`，没有挂卷，容器重建即丢；
   worker 的离线管线也从同一路径读模型，两个容器各自一份目录，跨服务预测会找不到产物。
2. **容器内无法克隆 GitHub**：worker 克隆仓库需要外网；宿主机代理（如 Clash 的 127.0.0.1:7897）
   在容器内不可达，部署后接仓库会一直 FAILED。
3. **迁移并发**：backend 与 worker 启动命令都执行 `alembic upgrade head`，首次启动两个进程同时迁移，
   MySQL 上存在竞争风险；且没有健康检查，worker 可能在 backend 迁移完成前就开始轮询。

## What Changes

- compose 增加共享模型卷 `models_data:/data/models`，backend 与 worker 都挂载，并显式设置 `JIT_MODELS_DIR`
- backend 增加健康检查；worker 改为 `depends_on: backend(service_healthy)`，启动命令不再重复迁移
- worker 透传代理环境变量（`HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY`）并加 `host.docker.internal` 映射，
  支持经宿主机代理克隆仓库；同时透传 Hugging Face 镜像端点
- `.env.example` 补充容器内代理、镜像端点等说明
- 新增 `docs/Docker部署.md`：安装 Docker Desktop、配置 `.env`、启动、验证、常见问题

## Capabilities

### New Capabilities

- `docker-deployment`：一键部署整套系统（MySQL + backend + worker + frontend）并持久化模型产物

### Modified Capabilities

- 无

## Impact

- 只改部署配置与文档：`docker-compose.yml`、`.env.example`、`docs/Docker部署.md`
- 不改业务代码、不改接口、不新增数据库迁移
- 本地演示库与 `su分支` 之外的代码不受影响；上线仍需走 PR 评审
