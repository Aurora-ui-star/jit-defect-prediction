"""仓储层：封装各实体的数据访问，供在线服务层与离线分析层共用。

在线服务只读、离线分析只写，两者都通过本层访问数据库，不直接写 SQL。
"""

from app.repositories.base import BaseRepo
from app.repositories.commit import CommitRepo
from app.repositories.dataset import DatasetRepo
from app.repositories.feature_vector import FeatureVectorRepo
from app.repositories.model_run import ModelRunRepo
from app.repositories.prediction import PredictionRepo
from app.repositories.repository import RepositoryRepo
from app.repositories.user import UserRepo
from app.repositories.user_setting import UserSettingRepo

__all__ = [
    "BaseRepo",
    "CommitRepo",
    "DatasetRepo",
    "FeatureVectorRepo",
    "ModelRunRepo",
    "PredictionRepo",
    "RepositoryRepo",
    "UserRepo",
    "UserSettingRepo",
]
