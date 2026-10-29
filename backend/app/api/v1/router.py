"""API v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    datasets,
    debug,
    distribution,
    health,
    models,
    predictions,
    repositories,
    samples,
    trend,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(datasets.router)
api_router.include_router(repositories.router)
api_router.include_router(predictions.router)
api_router.include_router(trend.router)
api_router.include_router(samples.router)
api_router.include_router(models.router)
api_router.include_router(distribution.router)

# 临时调试接口（变更 add-debug-console，skip_specs）：测试完成后连同此 import 一起删除。
api_router.include_router(debug.router)
