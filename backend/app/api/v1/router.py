"""API v1 路由聚合。

除健康检查与 `/auth/*` 外，全部业务路由统一要求登录（B1）。
"""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.v1.endpoints import (
    algorithms,
    audit,
    auth,
    datasets,
    debug,
    diff,
    distribution,
    health,
    models,
    predictions,
    repositories,
    samples,
    szz,
    training,
    trend,
)

api_router = APIRouter()

# 公开路由：健康检查与登录注册
api_router.include_router(health.router)
api_router.include_router(auth.router)

# 业务路由：统一挂登录依赖
PROTECTED_DEPENDENCIES = [Depends(get_current_user)]
api_router.include_router(datasets.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(repositories.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(predictions.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(trend.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(samples.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(models.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(distribution.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(algorithms.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(szz.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(diff.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(training.router, dependencies=PROTECTED_DEPENDENCIES)
api_router.include_router(audit.router, dependencies=PROTECTED_DEPENDENCIES)

# 临时调试接口（变更 add-debug-console，skip_specs）：测试完成后连同此 import 一起删除。
api_router.include_router(debug.router, dependencies=PROTECTED_DEPENDENCIES)
