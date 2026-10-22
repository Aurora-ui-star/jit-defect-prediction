"""API v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    datasets,
    health,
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

# 后续按《产品设计文档》4.3 API 清单逐步挂载：
#   models        -> API-06 模型评估结果
#   dataset 导出  -> API-08 导出样本集
