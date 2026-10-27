"""API v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    datasets,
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

# 8 个在线接口已全部挂载（API-01 ~ API-08）。
