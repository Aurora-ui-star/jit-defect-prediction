"""经典机器学习模型：逻辑回归 / 随机森林 / XGBoost / 朴素贝叶斯。

对应 OpenSpec 变更 `add-model-suite` 任务 5.1；模型清单见该变更 design.md 的 D4。

四种实现统一委托给 scikit-learn / XGBoost，共用固定随机种子以保证结果可复现；
依赖按需导入（见 :func:`app.offline.models.require`）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from app.models.model_run import ModelType
from app.offline.models import DefectModel, Features, Labels, as_features, as_labels, require

if TYPE_CHECKING:  # pragma: no cover - 仅供类型检查，避免与 hyperparams 形成循环导入
    from app.offline.hyperparams import Hyperparams

RANDOM_STATE = 20261015
"""固定随机种子：随机森林与 XGBoost 需要，保证同一份数据训练结果可复现。"""

N_ESTIMATORS = 200
"""树模型的树数量；样本规模不大，取较小值以控制训练耗时。"""


class _SklearnModel(DefectModel):
    """基于 scikit-learn 估计器的实现基类。"""

    category: ClassVar[str] = "classic"

    def __init__(self, hyperparams: Hyperparams | None = None) -> None:
        super().__init__(hyperparams)
        self._estimator: Any = None

    def _build_estimator(self) -> Any:
        """构造底层估计器；由子类实现。"""
        raise NotImplementedError

    def fit(
        self,
        features: Features,
        labels: Labels,
        *,
        history: Features | None = None,
        on_epoch: object = None,
    ) -> None:
        self._estimator = self._build_estimator()
        self._estimator.fit(as_features(features), as_labels(labels))

    def predict_proba(self, features: Features, *, history: Features | None = None) -> list[float]:
        if self._estimator is None:
            raise RuntimeError(f"{self.name} 尚未训练，请先调用 fit")
        probabilities = self._estimator.predict_proba(as_features(features))
        # 第 1 列为正类（引入缺陷）的概率
        return [float(value) for value in probabilities[:, 1]]


class LogisticRegressionModel(_SklearnModel):
    """逻辑回归：线性基线，系数可直接观察特征的影响方向。"""

    name: ClassVar[str] = ModelType.LOGISTIC.value

    def _build_estimator(self) -> Any:
        return require("sklearn.linear_model").LogisticRegression(
            C=float(self.hyperparams.get("C", 1.0)),
            max_iter=1000,
            random_state=RANDOM_STATE,
            class_weight="balanced",
        )


class RandomForestModel(_SklearnModel):
    """随机森林：对特征尺度不敏感，可输出特征重要性。"""

    name: ClassVar[str] = ModelType.RANDOM_FOREST.value

    def _build_estimator(self) -> Any:
        return require("sklearn.ensemble").RandomForestClassifier(
            n_estimators=int(self.hyperparams.get("n_estimators", N_ESTIMATORS)),
            random_state=RANDOM_STATE,
            n_jobs=1,
            class_weight="balanced_subsample",
        )


class XGBoostModel(_SklearnModel):
    """XGBoost：梯度提升树，表格类特征上通常表现最好。"""

    name: ClassVar[str] = ModelType.XGBOOST.value

    def _build_estimator(self) -> Any:
        return require("xgboost").XGBClassifier(
            n_estimators=int(self.hyperparams.get("n_estimators", N_ESTIMATORS)),
            max_depth=int(self.hyperparams.get("max_depth", 6)),
            learning_rate=float(self.hyperparams.get("learning_rate", 0.3)),
            random_state=RANDOM_STATE,
            n_jobs=1,
            eval_metric="logloss",
            verbosity=0,
        )

    def fit(
        self,
        features: Features,
        labels: Labels,
        *,
        history: Features | None = None,
        on_epoch: object = None,
    ) -> None:
        """按训练集负正比设置 scale_pos_weight，缓解缺陷样本稀少的问题。"""
        self._estimator = self._build_estimator()
        target = as_labels(labels)
        positives = int(sum(target))
        negatives = len(target) - positives
        if positives > 0:
            self._estimator.set_params(scale_pos_weight=negatives / positives)
        self._estimator.fit(as_features(features), target)


class NaiveBayesModel(_SklearnModel):
    """高斯朴素贝叶斯：计算开销小，作为对照基线。"""

    name: ClassVar[str] = ModelType.NAIVE_BAYES.value

    def _build_estimator(self) -> Any:
        # GaussianNB 的可调项是方差平滑；此前误写成 MultinomialNB 的 alpha，实际没生效
        return require("sklearn.naive_bayes").GaussianNB(
            var_smoothing=float(self.hyperparams.get("var_smoothing", 1e-9)),
            # 固定均衡先验，避免 90% 负例时先验把后验整体推向「无缺陷」。
            priors=[0.5, 0.5],
        )


CLASSIC_MODELS: dict[str, type[DefectModel]] = {
    model.name: model
    for model in (
        LogisticRegressionModel,
        RandomForestModel,
        XGBoostModel,
        NaiveBayesModel,
    )
}
"""经典机器学习模型：类型标识 → 模型类。"""

MODELS = CLASSIC_MODELS
"""供 :func:`app.offline.models.default_registry` 统一汇总。"""
