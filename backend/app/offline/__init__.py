"""离线分析层：只读本地仓库、只写数据库，与在线服务以数据库为唯一交界面。

当前提供仓库访问、Kamei 14 维特征计算与特征幂等落库；
缺陷标注（SZZ）与模型训练在后续变更中接入同一层。
"""

from app.offline.features import (
    ALL_FEATURES,
    BUGFIX_KEYWORDS,
    FEATURE_TO_COLUMN,
    HISTORY_FEATURES,
    REXP_WINDOW_DAYS,
    SIZE_FEATURES,
    commit_features,
    commit_size_and_diffusion,
    dirname_of,
    entropy,
    history_features,
    is_bugfix,
    size_and_diffusion,
    subsystem_of,
)
from app.offline.persist import feature_vector_kwargs, save_features
from app.offline.repo import CommitInfo, FileChange, GitRepo

__all__ = [
    "ALL_FEATURES",
    "BUGFIX_KEYWORDS",
    "FEATURE_TO_COLUMN",
    "HISTORY_FEATURES",
    "REXP_WINDOW_DAYS",
    "SIZE_FEATURES",
    "CommitInfo",
    "FileChange",
    "GitRepo",
    "commit_features",
    "commit_size_and_diffusion",
    "dirname_of",
    "entropy",
    "feature_vector_kwargs",
    "history_features",
    "is_bugfix",
    "save_features",
    "size_and_diffusion",
    "subsystem_of",
]
