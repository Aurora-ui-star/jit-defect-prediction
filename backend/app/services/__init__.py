"""服务层：编排业务逻辑，供在线接口与离线任务共用。

在线服务只读数据库、离线分析只写数据库，本层是二者的公共业务边界。
"""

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
    "dispatch_analysis",
    "list_repositories",
    "register_repository",
    "validate_max_commits",
    "validate_url",
]
