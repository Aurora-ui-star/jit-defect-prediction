"""按模块的风险分布（任务 7.10）。

属于趋势看板的统计能力：返回某仓库各模块的提交总数与高风险提交占比，
供前端绘制模块维度分布图。契约见 `add-defect-dashboard` 的 `web-console` 规格。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.errors import success
from app.db.session import get_db
from app.models.repository import Repository
from app.services.module_distribution import build_module_distribution
from app.tenancy import owned_repository

router = APIRouter(tags=["trend"])

DbSession = Annotated[Session, Depends(get_db)]


def _load_repository(
    db: Session, repository_id: int, principal: PrincipalDep | None = None
) -> Repository:
    return owned_repository(db, principal, repository_id)


@router.get(
    "/repositories/{repository_id}/risk-distribution",
    summary="查询按模块的风险分布",
)
def get_risk_distribution(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Path(ge=1, description="仓库标识")],
) -> dict:
    """返回该仓库各模块的提交总数与高风险提交占比（按当前生效模型）。

    仓库不存在返回 REPOSITORY_NOT_FOUND；无生效模型返回 PREDICTION_NOT_READY；
    尚无预测结果时返回空分布，不报错。
    """
    repository = _load_repository(db, repository_id, principal)
    distribution = build_module_distribution(db, repository)

    return success(
        {
            "repository_id": repository.id,
            "model_run_id": distribution.model_run_id,
            "model_scope": distribution.model_scope,
            "modules": [
                {
                    "module": item.module,
                    "commits": item.commits,
                    "high_risk_commits": item.high_risk_commits,
                    "high_risk_share": round(item.high_risk_share, 4),
                }
                for item in distribution.modules
            ],
        }
    )


__all__ = ["router"]
