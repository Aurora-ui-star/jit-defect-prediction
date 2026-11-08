"""FastAPI 应用入口。"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode, failure
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (  # noqa: F401 - 导入以注册全部表元数据
    CleaningRun,
    Commit,
    FeatureVector,
    ModelRun,
    Prediction,
    Repository,
    TrainingEpoch,
    User,
    UserSetting,
)
from app.offline.builtin_datasets import register_builtin_datasets
from app.services.model_management import cleanup_orphan_artifacts

logger = logging.getLogger(__name__)

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """本地 SQLite 内存库直接建表；MySQL 由 Alembic 迁移负责。"""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
        logger.info("SQLite 本地库已建表（%d 张）", len(Base.metadata.tables))

    settings = get_settings()
    # B8：启动时清理孤儿产物；pytest 下跳过，避免删掉本机真实模型
    if settings.cleanup_orphans_on_start and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            with SessionLocal() as session:
                removed = cleanup_orphan_artifacts(session)
            if removed:
                logger.info("启动时清理孤儿模型产物 %d 个", removed)
        except Exception:  # noqa: BLE001 - 清理失败不应阻止服务启动
            logger.warning("启动时清理孤儿模型产物失败", exc_info=True)
    yield


def create_app() -> FastAPI:
    """构建并配置 FastAPI 应用。"""
    settings = get_settings()
    # 注册内置公开数据集，供 API-07 / 数据集导入页使用（幂等，测试可自行覆盖同名 key）。
    register_builtin_datasets()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="即时软件缺陷预测系统（JIT Defect Prediction System）后端服务",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.api_prefix)

    @app.exception_handler(ApiError)
    async def _handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=failure(exc.code, exc.message))

    @app.exception_handler(Exception)
    async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("未处理异常: %s", exc)
        return JSONResponse(status_code=500, content=failure(ErrorCode.INTERNAL_ERROR))

    return app


app = create_app()
