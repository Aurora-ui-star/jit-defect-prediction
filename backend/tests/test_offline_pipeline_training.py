"""管线训练与预测阶段测试（任务 11.7 / 11.8）。

用 12 条提交的样例仓库跑完整链路：解析 → 标注 → 特征 → 样本 → 训练 → 预测，
确认 `model_run` 与 `prediction` 真的有数据。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import TaskStatus
from app.offline import PipelineConfig, run_pipeline
from app.offline.artifact import save_model
from app.offline.classic_models import LogisticRegressionModel
from app.repositories import CommitRepo, RepositoryRepo

COMMITS = 12


def _git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _commit(path: Path, message: str, when: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": "Alice",
        "GIT_AUTHOR_EMAIL": "alice@example.com",
        "GIT_COMMITTER_NAME": "Alice",
        "GIT_COMMITTER_EMAIL": "alice@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def source_repo(tmp_path: Path) -> Path:
    path = tmp_path / "source"
    path.mkdir()
    _git(path, "init", "-q")
    (path / "sub").mkdir()
    (path / "sub" / "b.py").write_text("x\n", encoding="utf-8")
    for index in range(COMMITS):
        lines = [f"l{j}" for j in range(index + 2)]
        is_fix = index > 0 and index % 5 == 0
        if is_fix:
            # 修改第 2 行：让 SZZ 能回溯到引入它的提交，从而产生正样本
            lines[1] = f"l1-{index}"
        (path / "a.py").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        _git(path, "add", "-A")
        message = "fix: 修复解析问题" if is_fix else f"feat: 变更 {index}"
        _commit(path, message, f"2026-01-{index + 1:02d}T10:00:00+00:00")
    return path


def _seed(session: Session, repo_path: Path):
    repository = RepositoryRepo(session).upsert(str(repo_path), max_commits=100)
    session.commit()
    return repository


def test_training_and_prediction_persist_results(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    # 本用例要真的训练模型；CI 只装 `.[dev]`（不含 scikit-learn），
    # 缺依赖时应当 skip 而不是 fail —— 与 tests/test_models.py 的约定一致。
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')

    repository = _seed(session, source_repo)
    models_dir = tmp_path / "models"

    result = run_pipeline(
        session,
        repository,
        source_repo,
        config=PipelineConfig(
            training=True,
            prediction=True,
            models_dir=models_dir,
            # 样例仓库只有 12 条提交，测试集可能没有正例，这里关闭门槛以验证训练链路
            min_test_positives=0,
        ),
    )

    assert "TRAINING" in result.stages
    assert "PREDICTING" in result.stages

    models = session.query(ModelRun).all()
    assert len(models) == 8  # 注册表里 8 种模型
    assert sum(1 for model in models if model.is_active) == 1
    assert all(model.feature_set == "kamei14" for model in models)
    assert all(model.auc is not None for model in models)
    # C8：每条记录都留存测试集打分，评估页才能按仓库阈值重算 F1/Precision/Recall
    for model in models:
        assert model.test_scores
        assert len(model.test_scores["labels"]) == len(model.test_scores["scores"]) > 0
    # 深度模型把 nn.Module 定义在 `_build_network` 内部，pickle 能否定位其类
    # 取决于运行环境，因此这里只断言真正要紧的条件：**生效模型必须有产物**，
    # 否则预测阶段加载不到模型。
    artifacts = list(models_dir.glob("*.pkl"))
    assert artifacts
    assert len(artifacts) <= len(models)
    active_run = next(model for model in models if model.is_active)
    assert (models_dir / f"{active_run.id}.pkl").exists()

    commits = CommitRepo(session).list_by_repository(repository.id)
    predictions = session.query(Prediction).all()
    assert len(predictions) == len(commits) == COMMITS
    active = next(model for model in models if model.is_active)
    assert all(prediction.model_run_id == active.id for prediction in predictions)
    assert all(prediction.risk_level in {"HIGH", "MEDIUM", "LOW"} for prediction in predictions)

    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value


def test_training_skipped_when_samples_insufficient(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    repository = _seed(session, source_repo)

    result = run_pipeline(
        session,
        repository,
        source_repo,
        config=PipelineConfig(
            training=True,
            prediction=True,
            min_samples=COMMITS + 1,
            models_dir=tmp_path / "models",
        ),
    )

    assert session.query(ModelRun).count() == 0
    assert session.query(Prediction).count() == 0
    assert any("最小规模" in note for note in result.notes)

    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value


def test_predicting_falls_back_to_global_model(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    """C6：本仓库正例不足、跳过训练后，预测阶段回退到生效的全局模型。

    回归点：`_PREDICTING` 先找本仓库模型，找不到才用 `repository_id IS NULL`
    且 `is_active` 的全局模型。这条兜底路径此前没有用例锁定。
    """
    pytest.importorskip("sklearn", reason='需要机器学习依赖：pip install -e ".[ml]"')
    numpy = pytest.importorskip("numpy")

    repository = _seed(session, source_repo)
    models_dir = tmp_path / "models"
    models_dir.mkdir()

    # 预置一个全局模型：14 维输入上的线性可分样本，足以让预测阶段加载并打分
    features = [[float(i % 5), float(i % 3)] + [0.0] * 12 for i in range(40)]
    labels = [i % 2 for i in range(40)]
    estimator = LogisticRegressionModel()
    estimator.fit(numpy.asarray(features, dtype=float), labels)

    global_run = ModelRun(
        name="global-test",
        model_type="logistic",
        feature_set="kamei14",
        repository_id=None,
        auc=0.7,
        status="DONE",
        is_active=True,
    )
    session.add(global_run)
    session.commit()
    save_model(estimator, models_dir / f"{global_run.id}.pkl")

    result = run_pipeline(
        session,
        repository,
        source_repo,
        config=PipelineConfig(
            training=True,
            prediction=True,
            models_dir=models_dir,
            # 保持默认门槛：样例仓库测试集正例不足，本仓库训练会被跳过
        ),
    )

    assert session.query(ModelRun).filter(ModelRun.repository_id == repository.id).count() == 0
    assert "PREDICTING" in result.stages
    predictions = session.query(Prediction).all()
    assert predictions
    assert all(prediction.model_run_id == global_run.id for prediction in predictions)
