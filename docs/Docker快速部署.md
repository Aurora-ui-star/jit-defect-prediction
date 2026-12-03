# Docker 快速部署（已有 Docker 的机器）

> 适用：电脑上已经装好 Docker（Docker Desktop / Docker Engine）。
> 完整说明与排错见 [Docker部署.md](./Docker部署.md)。

## 一、拉代码

PR #87 合入 dev 之前，先测 `su分支`：

```bash
git clone https://github.com/Aurora-ui-star/jit-defect-prediction.git
cd jit-defect-prediction
git checkout su分支
```

合入 dev 之后直接 `git checkout dev` 即可。

## 二、准备 .env

```bash
cp .env.example .env
```

编辑 `.env`，至少填这 5 个：

```dotenv
MYSQL_ROOT_PASSWORD=你自己设一个
MYSQL_DATABASE=jit
MYSQL_USER=jit
MYSQL_PASSWORD=你自己设一个
JIT_SECRET_KEY=用下面命令生成
```

生成 `JIT_SECRET_KEY`：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

> 如果克隆 GitHub 仓库失败，在 `.env` 里二选一：
> - 走镜像：`JIT_GIT_MIRROR_PREFIX=https://ghfast.top/`
> - 走宿主机代理：`HTTPS_PROXY=http://host.docker.internal:7897`（Clash 需开「允许局域网连接」）

## 三、启动

```bash
docker compose up -d --build
docker compose ps
```

首次构建约 **10~20 分钟**（torch 依赖较大，backend/worker 两个镜像各约 10GB）。
之后启动不需要 `--build`，`docker compose up -d` 几秒即可。

四个服务都应为 Up，其中 mysql、backend 为 healthy。

## 四、验证

| 地址 | 期望 |
|---|---|
| http://localhost:5173 | 前端登录页 |
| http://localhost:8000/docs | 接口文档 |
| http://localhost:8000/api/v1/health | `{"code":0,...,"database":"ok"}` |

登录页注册一个账号，或使用演示账号（如果存在）：`deploytest / deploy123`

建议走一遍：

1. 仓库管理 → 接入一个公开仓库，等状态变成「已完成」
2. 数据集 → 查看样本统计与清洗
3. 模型训练 → 选模型训练
4. 模型评估 → 看指标、调阈值
5. 预测 → 选模型给仓库打分
6. 风险提交 → 查看高风险清单与提交详情

## 五、常用命令

```bash
docker compose ps                  # 看容器状态
docker compose logs -f backend     # 看后端日志
docker compose logs -f worker      # 看离线分析日志
docker compose stop                # 停止（保留数据）
docker compose up -d               # 再启动
docker compose down                # 删除容器（保留卷，数据不丢）
docker compose down -v --rmi local # 彻底重来（删卷和本项目镜像）
```

数据持久化在三个卷里，`down` 不会丢：

| 卷 | 内容 |
|---|---|
| `mysql_data` | 数据库 |
| `models_data` | 训练出的 `.pkl`（backend 与 worker 共享） |
| `worker_repos` | 克隆下来的仓库 |

## 六、常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 启动报 `JIT_SECRET_KEY` 缺失 | `.env` 里该值为空，生成后填入 |
| worker 一直「克隆失败」 | 容器内没网 / 没代理：配 `JIT_GIT_MIRROR_PREFIX` 或 `HTTPS_PROXY` |
| 后端一直 unhealthy | 首次启动要跑迁移和加载依赖，等 1~2 分钟；超过 2 分钟看 `docker compose logs backend` |
| 端口冲突 | 3306 / 8000 / 5173 被占用，改 `docker-compose.yml` 的宿主机端口映射 |
| 磁盘不够 | 两个 ML 镜像约 20GB，预留 25GB+ |

## 七、本机已验证（Windows 11 + Docker Desktop 4.99）

- 四个容器 healthy，前端/接口/文档均可访问
- 注册登录成功
- worker 克隆 `pallets/itsdangerous`，300 提交分析 DONE
- backend 训练 logistic 完成（AUC 1.0，切分 240/60）
- 手动预测生成 300 条，风险列表正常
- `/data/models/1.pkl` 在 backend 与 worker 容器内均可见（共享卷生效）
