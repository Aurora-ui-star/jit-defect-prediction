"""离线分析管线测试（任务 11.1–11.6 / 11.9）。

用本地样例仓库跑完整前段（解析 → 标注 → 特征 → 样本），语义/训练/预测按配置开关。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureSet
from app.models.repository import TaskStatus
from app.offline import (
    EncodedText,
    PipelineConfig,
    default_steps,
    run_pipeline,
)
from app.offline import pipeline as pipeline_module
from app.offline.pipeline import (
    STAGE_FEATURES,
    STAGE_LABELING,
    STAGE_PARSING,
    STAGE_PREDICTING,
    STAGE_SAMPLES,
    STAGE_SEMANTIC,
    STAGE_TRAINING,
)
from app.repositories import CommitRepo, FeatureVectorRepo, RepositoryRepo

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
    """12 次提交，每 5 次为修复型提交，保证既有标签也有足够样本。"""
    path = tmp_path / "source"
    path.mkdir()
    _git(path, "init", "-q")
    (path / "sub").mkdir()
    (path / "sub" / "b.py").write_text("x\n", encoding="utf-8")

    for index in range(COMMITS):
        (path / "a.py").write_text("".join(f"l{j}\n" for j in range(index + 2)), encoding="utf-8")
        _git(path, "add", "-A")
        message = "fix: 修复解析问题" if index % 5 == 0 else f"feat: 变更 {index}"
        _commit(path, message, f"2026-01-{index + 1:02d}T10:00:00+00:00")
    return path


class FakeEncoder:
    """确定性假编码器：不依赖权重，便于验证语义阶段。"""

    model_name = "fake-encoder"
    embedding_dim = 4
    max_tokens = 100_000

    def encode(self, texts):
        return [EncodedText(vector=[0.5] * self.embedding_dim, truncated=False) for _ in texts]


def _seed(session: Session, repo_path: Path):
    repository = RepositoryRepo(session).upsert(str(repo_path), max_commits=100)
    session.commit()
    return repository


def test_default_stage_order() -> None:
    names = [step.name for step in default_steps(PipelineConfig())]

    assert names == [
        STAGE_PARSING,
        STAGE_LABELING,
        STAGE_FEATURES,
        STAGE_SEMANTIC,
        STAGE_SAMPLES,
        STAGE_TRAINING,
        STAGE_PREDICTING,
    ]


def test_disabled_stages_are_skipped(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)

    result = run_pipeline(session, repository, source_repo)

    assert result.stages == (STAGE_PARSING, STAGE_LABELING, STAGE_FEATURES, STAGE_SAMPLES)


def test_pipeline_writes_labels_features_and_samples(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)

    result = run_pipeline(session, repository, source_repo)

    commits = CommitRepo(session).list_by_repository(repository.id)
    assert len(commits) == COMMITS
    assert result.commits == COMMITS
    assert all(commit.is_defect_introducing is not None for commit in commits)
    assert result.labelled == COMMITS
    assert all(
        FeatureVectorRepo(session).get_by_commit(commit.id) is not None for commit in commits
    )
    assert result.featured == COMMITS
    assert result.samples == COMMITS

    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value
    assert repository.stage is None


def test_semantic_stage_switches_feature_set(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)
    repository.feature_sets = ["kamei14", FeatureSet.SEMANTIC.value]
    session.commit()

    result = run_pipeline(session, repository, source_repo, encoder=FakeEncoder())

    assert STAGE_SEMANTIC in result.stages
    for commit in CommitRepo(session).list_by_repository(repository.id):
        vector = FeatureVectorRepo(session).get_by_commit(commit.id)
        assert vector is not None
        assert vector.feature_set == "kamei14+semantic"
        assert vector.semantic_vector == [0.5] * 4


def test_semantic_stage_requires_encoder(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)
    repository.feature_sets = ["kamei14", FeatureSet.SEMANTIC.value]
    session.commit()

    with pytest.raises(RuntimeError):
        run_pipeline(session, repository, source_repo)

    session.refresh(repository)
    assert repository.status == TaskStatus.FAILED.value
    assert repository.stage == STAGE_SEMANTIC


def test_kamei_only_repository_skips_semantic_stage(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)
    repository.feature_sets = ["kamei14"]
    session.commit()

    result = run_pipeline(session, repository, source_repo, encoder=FakeEncoder())

    assert STAGE_SEMANTIC not in result.stages
    for commit in CommitRepo(session).list_by_repository(repository.id):
        vector = FeatureVectorRepo(session).get_by_commit(commit.id)
        assert vector is not None
        assert vector.feature_set == "kamei14"
        assert vector.semantic_vector is None


def test_failure_keeps_stage_and_completed_data(
    session: Session, source_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _seed(session, source_repo)

    def boom(_context) -> None:
        raise RuntimeError("特征阶段炸了")

    monkeypatch.setattr(pipeline_module, "_features", boom)

    with pytest.raises(RuntimeError):
        run_pipeline(session, repository, source_repo)

    session.refresh(repository)
    assert repository.status == TaskStatus.FAILED.value
    from app.models.repository import AnalysisStage

    assert repository.stage == AnalysisStage.FEATURE.value

    # 失败前的解析与标注结果保留
    commits = CommitRepo(session).list_by_repository(repository.id)
    assert len(commits) == COMMITS
    assert all(commit.is_defect_introducing is not None for commit in commits)


def test_rerun_is_idempotent(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)
    run_pipeline(session, repository, source_repo)
    first = CommitRepo(session).count_by_repository(repository.id)
    vectors = FeatureVectorRepo(session).count()

    RepositoryRepo(session).upsert(str(source_repo), max_commits=100)
    session.commit()
    result = run_pipeline(session, repository, source_repo)

    assert result.commits == first == COMMITS
    assert FeatureVectorRepo(session).count() == vectors == COMMITS


def test_insufficient_samples_records_note(session: Session, source_repo: Path) -> None:
    repository = _seed(session, source_repo)

    result = run_pipeline(
        session,
        repository,
        source_repo,
        config=PipelineConfig(min_samples=COMMITS + 1),
    )

    assert result.samples == 0
    assert any("最小规模" in note for note in result.notes)

    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value


def test_history_windows_pad_early_commits() -> None:
    """窗口长度固定为 K×14；前序提交不足时补零，不报错。"""
    from datetime import UTC, datetime

    from app.offline.features import ALL_FEATURES
    from app.offline.pipeline import history_windows
    from app.offline.samples import Sample

    width = len(ALL_FEATURES)
    samples = [
        Sample(
            commit_hash=f"c{index}",
            committed_at=datetime(2026, 1, 1, tzinfo=UTC),
            features={name: float(index) for name in ALL_FEATURES},
            label=0,
        )
        for index in range(3)
    ]
    windows = history_windows(samples, steps=2)

    assert len(windows["c0"]) == 2 * width
    assert windows["c0"] == [0.0] * (2 * width)
    assert windows["c1"][:width] == [0.0] * width
    assert windows["c1"][width:] == [0.0] * width
    assert windows["c2"][:width] == [0.0] * width
    assert windows["c2"][width:] == [1.0] * width


def test_pipeline_stages_map_to_analysis_stages() -> None:
    """管线内部阶段必须映射到 AnalysisStage，否则前端进度条拿不到可展示的阶段。"""
    from app.models.repository import AnalysisStage
    from app.offline.pipeline import STAGE_TO_ANALYSIS

    assert set(STAGE_TO_ANALYSIS.values()) == {
        AnalysisStage.PARSE.value,
        AnalysisStage.LABEL.value,
        AnalysisStage.FEATURE.value,
        AnalysisStage.SEMANTIC.value,
        AnalysisStage.TRAIN.value,
        AnalysisStage.PREDICT.value,
    }


def test_pipeline_skips_labeling_when_repository_requests_it(
    session: Session, source_repo: Path
) -> None:
    """仓库开启跳过标注时，解析与特征照常写入，但标签为空、样本为空、不建模型。"""
    from app.models.model_run import ModelRun

    repository = RepositoryRepo(session).upsert(
        str(source_repo), max_commits=100, skip_labeling=True
    )
    session.commit()

    result = run_pipeline(session, repository, source_repo)

    assert STAGE_LABELING not in result.stages
    commits = CommitRepo(session).list_by_repository(repository.id)
    assert len(commits) == COMMITS
    assert all(commit.is_defect_introducing is None for commit in commits)
    assert all(
        FeatureVectorRepo(session).get_by_commit(commit.id) is not None for commit in commits
    )
    assert result.samples == 0
    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value
    assert session.query(ModelRun).count() == 0
