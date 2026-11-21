# Docker 部署指南

> 只想快速跑起来：见 [Docker快速部署.md](./Docker快速部署.md)（已有 Docker 的机器，三分钟版）。

本文说明如何用 Docker Compose 一键启动整套系统（MySQL + 后端 + 离线 worker + 前端）。
适合验收机器、演示机器，以及不想在宿主机装 Python/Node/MySQL 的场景。

## 1. 前置条件

- Windows 10/11 或 macOS / Linux
- **Docker Desktop**（Windows 需启用 WSL2 与虚拟化，安装后重启一次）
- 空闲内存建议 ≥ 8 GB（后端镜像带 torch / sklearn，首次构建较慢）
- 端口 `3306`、`8000`、`5173` 未被占用

验证安装：

```bash
docker --version
docker compose version
```

## 2. 准备配置

```bash
# 在仓库根目录
cp .env.example .env
```

编辑 `.env`，至少修改：

| 变量 | 说明 |
|---|---|
| `MYSQL_ROOT_PASSWORD` | MySQL root 口令 |
| `MYSQL_DATABASE` | 数据库名，默认 `jit` |
| `MYSQL_USER` / `MYSQL_PASSWORD` | 业务账号 |
| `JIT_SECRET_KEY` | 登录 token 的 HMAC 密钥，必填；生成方式见下 |

生成密钥：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

如果 worker 需要克隆 GitHub 而宿主机走代理，在 `.env` 里补：

```dotenv
HTTP_PROXY=http://host.docker.internal:7897
HTTPS_PROXY=http://host.docker.internal:7897
ALL_PROXY=http://host.docker.internal:7897
```

> 容器里的 `127.0.0.1` 指向容器自身，必须用 `host.docker.internal`；Clash 等代理软件要开启
> 「允许局域网连接」。无法用代理时，也可以设置 `JIT_GIT_MIRROR_PREFIX=https://ghfast.top/`。

## 3. 启动

```bash
docker compose up -d --build
```

首次构建会拉取基础镜像并安装 ML 依赖，通常 10~20 分钟；之后重启只需几秒。

查看状态：

```bash
docker compose ps
```

四个服务都应为 `running`，其中 `backend` 与 `mysql` 为 `healthy`。

## 4. 验证

| 地址 | 期望 |
|---|---|
| http://localhost:5173 | 前端登录页 |
| http://localhost:8000/docs | 接口文档 |
| http://localhost:8000/api/v1/health | `{"status":"ok"}` |

注册或使用演示账号登录后，走一遍：

1. 仓库管理 → 接入一个公开仓库（worker 会克隆、解析）
2. 数据集 → 查看样本统计
3. 模型训练 → 选模型训练
4. 模型评估 → 看指标、调阈值
5. 预测 → 选模型给仓库打分
6. 风险提交 → 查看高风险清单

## 5. 数据持久化

| 卷 | 内容 | 说明 |
|---|---|---|
| `mysql_data` | 数据库 | `docker compose down` 不删；`down -v` 会清空 |
| `worker_repos` | 克隆下来的仓库 | 容器重建后可复用，不必重新克隆 |
| `models_data` | 训练出的 `.pkl` | backend 与 worker 共享，容器重建不丢模型 |

备份模型：

```bash
docker run --rm -v jit-defect-prediction_models_data:/data -v ${PWD}:/backup alpine \
  tar czf /backup/models.tar.gz -C /data .
```

## 6. 常见问题

### 6.1 启动报 `JIT_SECRET_KEY` 缺失

`.env` 里 `JIT_SECRET_KEY` 为空。生成一个填进去，再 `docker compose up -d`。

### 6.2 worker 一直卡在「克隆失败」

```bash
docker compose logs worker --tail=50
```

- `Could not connect to server`：容器内没有外网/代理。检查 `.env` 的 `HTTPS_PROXY` 是否为
  `host.docker.internal` 地址，以及宿主机代理是否允许局域网。
- 证书错误：代理软件未开启 TLS 透传，或换 `JIT_GIT_MIRROR_PREFIX`。

### 6.3 后端健康检查一直不通过

镜像首次启动要跑迁移 + 加载依赖，`start_period` 已设为 60s；超过 2 分钟仍 unhealthy 时：

```bash
docker compose logs backend --tail=100
```

### 6.4 端口冲突

```bash
netstat -ano | findstr :8000
```

改 `docker-compose.yml` 里的宿主机端口映射，例如 `"18000:8000"`。

### 6.5 想彻底重来

```bash
docker compose down -v --rmi local   # 删除容器、卷和本项目镜像
docker compose up -d --build
```

## 7. 停止

```bash
docker compose stop        # 停止但保留容器与数据
docker compose down        # 删除容器，保留卷（数据不丢）
```
