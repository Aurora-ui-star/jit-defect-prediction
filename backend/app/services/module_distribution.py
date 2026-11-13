"""按模块的风险分布聚合（任务 7.10）。

口径与风险列表、趋势看板保持一致：

- 只统计**当前生效模型**有预测结果的提交；
- 一次提交触及多个模块时，在每个模块下各计一次（提交数按模块去重）；
- `commit.modules` 为 NULL 的旧记录不计入，重新分析仓库后自动回填；
- 没有预测结果时返回空分布，不报错（规格「模块无数据」场景）。

需求见 `add-defect-dashboard` 的 `web-console`「按模块的风险分布」。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.commit import Commit
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository


@dataclass(frozen=True)
class ModuleRisk:
    """单个模块的提交规模与高风险规模。"""

    module: str
    commits: int
    high_risk_commits: int

    @property
    def high_risk_share(self) -> float:
        return self.high_risk_commits / self.commits if self.commits else 0.0


@dataclass(frozen=True)
class ModuleDistribution:
    """某仓库在生效模型下的模块分布。"""

    model_run_id: int
    modules: list[ModuleRisk]
    #: `repo` / `cross` / `global`，与风险列表同源
    model_scope: str = "repo"


def build_module_distribution(session: Session, repository: Repository) -> ModuleDistribution:
    """按模块聚合风险；无可用模型抛 PREDICTION_NOT_READY。"""
    from app.services.prediction import resolve_review_model

    resolved = resolve_review_model(session, repository.id)
    if resolved is None:
        raise ApiError(ErrorCode.PREDICTION_NOT_READY)
    model = resolved.model

    stmt = (
        select(Commit.modules, Prediction.risk_level)
        .join(Prediction, Prediction.commit_id == Commit.id)
        .where(
            Commit.repository_id == repository.id,
            Prediction.model_run_id == model.id,
        )
    )

    stats: dict[str, list[int]] = {}
    for modules, risk_level in session.execute(stmt):
        for module in modules or ():
            entry = stats.setdefault(module, [0, 0])
            entry[0] += 1
            if risk_level == RiskLevel.HIGH.value:
                entry[1] += 1

    # 提交数多者在前；并列按模块名，保证同一批数据每次顺序一致。
    ordered = sorted(stats.items(), key=lambda item: (-item[1][0], item[0]))
    return ModuleDistribution(
        model_run_id=model.id,
        modules=[
            ModuleRisk(module=module, commits=commits, high_risk_commits=high)
            for module, (commits, high) in ordered
        ],
        model_scope=resolved.scope,
    )
