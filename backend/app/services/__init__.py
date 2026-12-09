"""服务层：编排业务逻辑，供在线接口与离线任务共用。

在线服务只读数据库、离线分析只写数据库，本层是二者的公共业务边界。
"""

from app.services.model_runs import (
    ActivationOutcome,
    list_model_evaluations,
    register_best_model,
    register_default_model,
)
from app.services.prediction import (
    CommitDetail,
    RiskListItem,
    RiskListPage,
    get_commit_detail,
    list_risk_predictions,
)
from app.services.repository import (
    GIT_URL_PATTERN,
    dispatch_analysis,
    list_repositories,
    register_repository,
    validate_max_commits,
    validate_url,
)

__all__ = [
    "GIT_URL_PATTERN",
    "ActivationOutcome",
    "CommitDetail",
    "RiskListItem",
    "RiskListPage",
    "dispatch_analysis",
    "get_commit_detail",
    "list_model_evaluations",
    "list_repositories",
    "list_risk_predictions",
    "register_best_model",
    "register_default_model",
    "register_repository",
    "validate_max_commits",
    "validate_url",
]
