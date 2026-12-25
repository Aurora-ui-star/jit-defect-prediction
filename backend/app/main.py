"""FastAPI 应用入口。"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

import app.models  # noqa: F401 - 导入包以注册全部表元数据
from app import __version__
from app.api.v1.router import api_router
from app.core.config import DEFAULT_SECRET_KEY, get_settings
from app.core.errors import ApiError, ErrorCode, failure
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.offline.builtin_datasets import register_builtin_datasets
from app.services.model_management import cleanup_orphan_artifacts

logger = logging.getLogger(__name__)

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://localhost:5173",
    "https://127.0.0.1:5173",
]

#: Swagger 分组说明，顺序即页面展示顺序（按使用流程排列）。
OPENAPI_TAGS = [
    {"name": "health", "description": "健康检查与服务存活探测。"},
    {"name": "auth", "description": "注册、登录、当前用户与用户设置。"},
    {
        "name": "repositories",
        "description": "仓库接入、分析任务、风险阈值、删除与清洗预览。",
    },
    {"name": "training", "description": "训练批次、逐轮指标、全局模型与设为生效。"},
    {
        "name": "predictions",
        "description": "风险提交列表、提交详情、行级定位与指定模型预测。",
    },
    {"name": "models", "description": "模型评估结果查询与模型生命周期管理。"},
    {"name": "datasets", "description": "公开数据集与 CSV 样本导入。"},
    {"name": "samples", "description": "样本浏览、统计、清洗与导出。"},
    {"name": "trend", "description": "缺陷引入趋势与按模块的风险分布。"},
    {"name": "algorithms", "description": "算法清单与可调参数元数据。"},
    {"name": "debug", "description": "临时调试接口（答辩前删除）。"},
]

SWAGGER_UI_PARAMETERS = {
    "docExpansion": "none",
    "filter": True,
    "persistAuthorization": True,
    "displayRequestDuration": True,
}


def _needs_batch_recovery() -> bool:
    """是否需要复位上次进程遗留的训练批次。

    内存 SQLite 每个进程都是新的空库，不存在「上次留下的 RUNNING」；
    文件型 SQLite（本地 API + 离线 worker 联调的标准配置）与 MySQL 一样会残留。
    """
    return not (engine.dialect.name == "sqlite" and engine.url.database in (None, "", ":memory:"))


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """本地 SQLite 内存库直接建表；MySQL 由 Alembic 迁移负责。"""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
        logger.info("SQLite 本地库已建表（%d 张）", len(Base.metadata.tables))

    settings = get_settings()
    if settings.secret_key == DEFAULT_SECRET_KEY and not os.environ.get("PYTEST_CURRENT_TEST"):
        # 默认密钥写在仓库里，等于公开——任何人拿到源码就能伪造登录 token
        logger.warning(
            "JIT_SECRET_KEY 未设置，正在使用内置开发密钥；部署到任何共享环境前必须通过环境变量覆盖"
        )
    # B8：启动时清理孤儿产物；pytest 下跳过，避免删掉本机真实模型
    if settings.cleanup_orphans_on_start and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            with SessionLocal() as session:
                removed = cleanup_orphan_artifacts(session)
            if removed:
                logger.info("启动时清理孤儿模型产物 %d 个", removed)
        except Exception:  # noqa: BLE001 - 清理失败不应阻止服务启动
            logger.warning("启动时清理孤儿模型产物失败", exc_info=True)

    # 只有「进程内共享」的内存 SQLite 看不到上次进程留下的批次；
    # 文件型 SQLite（本地 API + worker 联调的标准配置）重启后同样会残留 RUNNING，需要复位。
    if _needs_batch_recovery() and not os.environ.get("PYTEST_CURRENT_TEST"):
        # 后台训练线程随进程消失，把残留批次标记为失败，避免页面一直轮询 RUNNING
        from app.services.training_batches import recover_interrupted_batches

        try:
            interrupted = recover_interrupted_batches()
            if interrupted:
                logger.warning("标记 %d 个中断的训练批次为失败", interrupted)
        except Exception:  # noqa: BLE001 - 恢复失败不应阻止服务启动
            logger.warning("恢复中断训练批次失败", exc_info=True)
    yield


def create_app() -> FastAPI:
    """构建并配置 FastAPI 应用。"""
    settings = get_settings()
    # 注册内置公开数据集，供 API-07 / 数据集导入页使用（幂等，测试可自行覆盖同名 key）。
    register_builtin_datasets()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "即时软件缺陷预测系统（JIT Defect Prediction System）后端服务。\n\n"
            "- 统一响应信封：`{code, message, data, traceId}`，`code=0` 表示成功；\n"
            "- 除 `/health` 与 `/auth/*` 外均需登录，Swagger 里先调登录接口拿 token；\n"
            "- 接口路径统一以 `/api/v1` 开头。"
        ),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        swagger_ui_parameters=SWAGGER_UI_PARAMETERS,
        lifespan=lifespan,
    )

    @app.get("/", include_in_schema=False)
    async def _index() -> RedirectResponse:
        """根路径直接跳转到 Swagger UI。"""
        return RedirectResponse(url="/docs")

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
