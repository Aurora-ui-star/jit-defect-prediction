# docker-deployment Specification

## Purpose
提供可复现的容器化部署方式：通过 Docker Compose 一键启动数据库、后端、离线 worker 与前端，并支持健康检查与模块拆分。

## Requirements

### Requirement: 一键启动整套系统

`docker compose up -d --build` SHALL 启动 MySQL、backend、worker、frontend 四个服务，
无需在宿主机安装 Python、Node 或 MySQL。

#### Scenario: 首次启动
- **WHEN** 宿主机已安装 Docker Desktop，且 `.env` 中包含 MySQL 口令与 `JIT_SECRET_KEY`
- **THEN** 四个容器启动，backend 健康检查通过后可访问 `http://localhost:8000/docs`、`http://localhost:5173`

#### Scenario: 缺少密钥
- **WHEN** `.env` 中 `JIT_SECRET_KEY` 为空
- **THEN** compose 直接报错退出，不启动服务

### Requirement: 模型产物跨服务共享

backend 与 worker SHALL 共享模型产物目录，训练产生的模型 SHALL 在容器重建后保留。

#### Scenario: 在线训练后离线预测
- **WHEN** backend 完成一次训练并写入模型产物
- **THEN** worker 执行离线预测时能读取同一份产物，容器重建后产物仍存在

### Requirement: 容器内可克隆仓库

worker SHALL 支持通过环境变量配置代理访问 GitHub。

#### Scenario: 配置代理
- **WHEN** `.env` 设置 `HTTPS_PROXY=http://host.docker.internal:7897`
- **THEN** worker 内 `git clone` 走代理，接入仓库后分析可进入 DONE

#### Scenario: 未配置代理
- **WHEN** 未设置代理变量且网络不可达 GitHub
- **THEN** 任务状态为 FAILED，日志明确指出克隆失败，不影响其他容器
