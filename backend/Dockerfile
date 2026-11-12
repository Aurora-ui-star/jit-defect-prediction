FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 训练接口（POST /repositories/{id}/train）在 API 进程内执行，需要 sklearn / torch 等
# ML 依赖；默认不装以保持镜像体积，部署需要在线训练时用 --build-arg INSTALL_ML=true。
# docker-compose 已为 backend 服务默认打开（见 docker-compose.yml）。
ARG INSTALL_ML=false

COPY pyproject.toml README.md ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

RUN if [ "$INSTALL_ML" = "true" ]; then \
        pip install --no-cache-dir ".[ml]"; \
    else \
        pip install --no-cache-dir .; \
    fi

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
