"""FastAPI 应用入口。"""

from __future__ import annotations

import logging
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
from app.db.session import engine
from app.models import (  # noqa: F401 - 导入以注册全部表元数据
    CleaningRun,
    Commit,
    FeatureVector,
    ModelRun,
    Prediction,
    Repository,
    User,
    UserSetting,
)
from app.offline.builtin_datasets import register_builtin_datasets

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
