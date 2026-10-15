"""API v1 路由聚合。"""

from fastapi import APIRouter

from app.api.v1.endpoints import datasets, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(datasets.router)

# 后续按《产品设计文档》4.3 API 清单逐步挂载：
#   repositories  -> API-01 创建仓库分析任务 / API-02 查询仓库列表
#   predictions   -> API-03 风险提交列表 / API-04 提交详情
#   trend         -> API-05 缺陷引入趋势
#   models        -> API-06 模型评估结果
#   dataset 导出  -> API-08 导出样本集
