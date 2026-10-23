"""API v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    datasets,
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

# 《产品设计文档》4.3 的 API-01 ~ API-08 已全部挂载：
#   API-01/02 repositories、API-03/04 predictions、API-05 trend、
#   API-06 models、API-07 datasets、API-08 samples
