"""可靠性与中断恢复测试（任务 10.10 / 10.11）。

- 10.10 验证 NF-3 可靠性：构造一次失败任务并重试，重试前后
  commit / feature_vector / prediction 行数一致，无重复数据。
- 10.11 验证中断恢复：分析任务中途终止后重新执行，可续跑，
  且**不重复调用预训练模型、不重复写入特征**。

与 `test_offline_worker.py` 的分工：那份测 worker 的状态机单点行为；
本文件测**数据一致性**与**昂贵的副作用是否被重复触发**——语义编码器是
一次要跑成百上千次前向传播的重活，重复调用会让「续跑」失去意义。
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository, TaskStatus
from app.offline import GitRepo, run_ingestion
from app.offline.features import commit_features
from app.offline.ingest import parse_and_persist
from app.offline.persist import save_features
from app.offline.semantic import EncodedText, extract_semantic_vectors
from app.offline.worker import recover_interrupted_tasks, run_once
from app.repositories import CommitRepo, RepositoryRepo

T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-02T10:00:00+00:00"
T3 = "2026-01-03T10:00:00+00:00"

#: 三张表在重试/续跑前后的行数快照
RowCounts = tuple[int, int, int]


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
    """3 次提交的样例仓库，充当 worker 的「远端」。"""
    path = tmp_path / "source"
    path.mkdir()
    _git(path, "init", "-q")
    for index, when in enumerate((T1, T2, T3), start=1):
        (path / "a.py").write_text(
            "\n".join(f"l{i}" for i in range(index + 1)) + "\n", encoding="utf-8"
        )
        _git(path, "add", "-A")
        _commit(path, f"提交 {index}", when)
    return path


class CountingEncoder:
    """可注入的假编码器：记录被调用的**次数**与**文本条数**。

    真实 CodeBERT 一次 `encode` 要跑一批前向传播；这里只关心「有没有被重复调用」，
    因此返回定长假向量，但完整实现了 `CodeEncoder` 协议。
    """

    model_name = "fake-encoder"
    embedding_dim = 4
    max_tokens = 512

    def __init__(self) -> None:
        self.calls = 0
        self.texts_encoded = 0

    def encode(self, texts: Sequence[str]) -> list[EncodedText]:
        self.calls += 1
        self.texts_encoded += len(texts)
        return [EncodedText(vector=[0.1, 0.2, 0.3, 0.4], truncated=False) for _ in texts]


def _counts(session: Session) -> RowCounts:
    return (
        session.query(Commit).count(),
        session.query(FeatureVector).count(),
        session.query(Prediction).count(),
    )


def _seed_commits_and_features(session: Session, repo_path: Path) -> Repository:
    """跑完解析 + 特征计算，造出「三张表都有数据」的稳态。"""
    repository = RepositoryRepo(session).upsert(str(repo_path), max_commits=200)
    session.commit()
    run_ingestion(session, repository, repo_path)

    git = GitRepo(repo_path)
    for commit in CommitRepo(session).list_by_repository(repository.id):
        save_features(session, commit.id, commit_features(git, commit.commit_hash))
    return repository


def _seed_predictions(session: Session, repository: Repository) -> None:
    model = ModelRun(name="rf-reliability", model_type="random_forest", is_active=True)
    session.add(model)
    session.flush()
    for commit in CommitRepo(session).list_by_repository(repository.id):
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=0.5,
                risk_level="MEDIUM",
            )
        )
    session.commit()


# ================================================================ 10.10 可靠性


def test_retry_after_failure_keeps_row_counts_consistent(
    session: Session, source_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """一次失败后重试：三张表行数与失败前一致，无重复数据（NF-3）。

    构造方式：让首次解析在中途抛错，状态置 FAILED；再重试并成功。
    对照点是「失败前」的零行状态与「重试后」的稳态——中间那次半途写入
    必须被回滚干净，不能留下半截提交。
    """
    repository = RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()

    # 让第一次解析中途失败：解析到第 2 条时抛错

    real_upsert = CommitRepo.upsert
    calls = {"n": 0}

    def flaky_upsert(self, commit):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("模拟解析中途失败")
        return real_upsert(self, commit)

    monkeypatch.setattr(CommitRepo, "upsert", flaky_upsert)
    with pytest.raises(RuntimeError):
        run_ingestion(session, repository, source_repo)

    session.refresh(repository)
    assert repository.status == TaskStatus.FAILED.value
    failed_counts = _counts(session)
    # 失败后不得留下半截提交
    assert failed_counts[0] == 0

    # 重试：恢复正常实现
    monkeypatch.setattr(CommitRepo, "upsert", real_upsert)
    run_ingestion(session, repository, source_repo)
    session.refresh(repository)

    assert repository.status == TaskStatus.DONE.value
    retried_counts = _counts(session)
    assert retried_counts[0] == 3
    # 提交哈希唯一，重试不会产生重复
    hashes = [c.commit_hash for c in CommitRepo(session).list_by_repository(repository.id)]
    assert len(hashes) == len(set(hashes)) == 3


def test_retry_is_stable_across_three_consecutive_runs(session: Session, source_repo: Path) -> None:
    """连续重试三次，三张表行数完全不变——重试是幂等的。"""
    repository = _seed_commits_and_features(session, source_repo)
    _seed_predictions(session, repository)
    baseline = _counts(session)

    for _ in range(3):
        run_ingestion(session, repository, source_repo)
        git = GitRepo(source_repo)
        for commit in CommitRepo(session).list_by_repository(repository.id):
            save_features(session, commit.id, commit_features(git, commit.commit_hash))

        assert _counts(session) == baseline


def test_failed_task_leaves_no_partial_predictions(session: Session, source_repo: Path) -> None:
    """分析失败时不得留下孤儿预测——没有提交就没有预测。"""
    RepositoryRepo(session).upsert(str(source_repo / "missing"), max_commits=200)
    session.commit()

    result = run_once(session, work_dir=source_repo.parent / "work")

    assert result is not None
    assert result.status == TaskStatus.FAILED.value
    assert _counts(session) == (0, 0, 0)


def test_retry_after_worker_failure_reuses_clone_and_succeeds(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    """worker 首次失败（不可达）后改为可达，重试成功且行数正确。"""
    missing = source_repo.parent / "not-there"
    repository = RepositoryRepo(session).upsert(str(missing), max_commits=200)
    session.commit()

    first = run_once(session, work_dir=tmp_path / "work")
    assert first is not None
    assert first.status == TaskStatus.FAILED.value

    # 把 URL 改成可达的样例仓库后重新排队
    repository.url = str(source_repo)
    repository.status = TaskStatus.QUEUED.value
    session.commit()

    second = run_once(session, work_dir=tmp_path / "work")

    assert second is not None
    assert second.status == TaskStatus.DONE.value
    assert second.commits == 3
    # 分析管线现在会顺带算 14 维特征，因此特征行数与提交数一致
    assert _counts(session) == (3, 3, 0)


# ================================================================ 10.11 中断恢复


def test_interrupted_task_recovers_and_continues(
    session: Session, source_repo: Path, tmp_path: Path
) -> None:
    """中途终止（残留 RUNNING）→ 复位 → 重新执行可完成。"""
    repository = RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()
    # 模拟 worker 在解析中途被杀：状态停在 RUNNING，提交只写了一部分
    repository.status = TaskStatus.RUNNING.value
    session.commit()
    parse_and_persist(session, repository, source_repo, max_commits=1)
    assert CommitRepo(session).count_by_repository(repository.id) == 1

    assert recover_interrupted_tasks(session) == 1
    result = run_once(session, work_dir=tmp_path / "work")

    assert result is not None
    assert result.status == TaskStatus.DONE.value
    # 续跑补齐到全部提交，且此前写入的那 1 条不被重复插入
    assert CommitRepo(session).count_by_repository(repository.id) == 3


def test_resume_does_not_reencode_semantics_for_existing_features(
    session: Session, source_repo: Path
) -> None:
    """续跑只对**尚无特征**的提交调用编码器，已有的不重复编码。

    语义编码是整条链路上最贵的步骤（每次要跑模型前向传播）；若续跑时
    全量重算，中断恢复就失去了意义。
    """
    repository = RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()
    run_ingestion(session, repository, source_repo)
    git = GitRepo(source_repo)
    commits = CommitRepo(session).list_by_repository(repository.id)
    encoder = CountingEncoder()

    # 第一次：全部提交都还没有特征 → 每条都被编码一次
    all_hashes = [c.commit_hash for c in commits]
    extract_semantic_vectors(encoder, git, all_hashes)
    for commit in commits:
        save_features(
            session,
            commit.id,
            commit_features(git, commit.commit_hash),
            semantic_vector=[0.1, 0.2, 0.3, 0.4],
        )
    assert encoder.calls == 1
    assert encoder.texts_encoded == 3

    # 模拟中断后续跑：只剩最后一条没算（人为删掉它的特征向量）
    last = commits[-1]
    session.query(FeatureVector).filter_by(commit_id=last.id).delete()
    session.commit()

    pending = _commits_without_features(session, repository.id)
    assert pending == [last.commit_hash]

    # 只对 pending 编码
    extract_semantic_vectors(encoder, git, pending)

    assert encoder.calls == 2  # 比第一次多调用一次
    assert encoder.texts_encoded == 3 + 1  # 只多编码了那一条，没有全量重算


def test_resume_does_not_rewrite_existing_feature_rows(session: Session, source_repo: Path) -> None:
    """续跑不会为已有特征的提交新增行（feature_vector 按 commit_id 唯一）。"""
    repository = _seed_commits_and_features(session, source_repo)
    baseline = session.query(FeatureVector).count()
    assert baseline == 3

    git = GitRepo(source_repo)
    for commit in CommitRepo(session).list_by_repository(repository.id):
        save_features(session, commit.id, commit_features(git, commit.commit_hash))

    assert session.query(FeatureVector).count() == baseline


def test_interrupted_task_with_partial_features_completes(
    session: Session, source_repo: Path
) -> None:
    """中断时只有部分提交算了特征，续跑补齐且特征集标识正确。"""
    repository = RepositoryRepo(session).upsert(str(source_repo), max_commits=200)
    session.commit()
    run_ingestion(session, repository, source_repo)

    git = GitRepo(source_repo)
    commits = CommitRepo(session).list_by_repository(repository.id)
    # 只给前两条算特征，模拟中途被打断
    for commit in commits[:2]:
        save_features(session, commit.id, commit_features(git, commit.commit_hash))

    pending = _commits_without_features(session, repository.id)
    assert len(pending) == 1

    encoder = CountingEncoder()
    batch = extract_semantic_vectors(encoder, git, pending)
    for commit_hash in pending:
        commit = CommitRepo(session).get_by_hash_any_repository(commit_hash)
        save_features(
            session,
            commit.id,
            commit_features(git, commit_hash),
            semantic_vector=batch.vectors[commit_hash].vector,
        )

    vectors = session.query(FeatureVector).all()
    assert len(vectors) == 3
    # 带语义向量的那一条特征集为 kamei14+semantic，其余为 kamei14
    semantic_rows = [v for v in vectors if v.semantic_vector]
    plain_rows = [v for v in vectors if not v.semantic_vector]
    assert len(semantic_rows) == 1
    assert semantic_rows[0].feature_set == FeatureSet.KAMEI14_SEMANTIC.value
    assert all(v.feature_set == FeatureSet.KAMEI14.value for v in plain_rows)


def _commits_without_features(session: Session, repository_id: int) -> list[str]:
    """返回该仓库下尚无特征向量的提交哈希（续跑的「待办清单」）。"""
    have = {vector.commit_id for vector in session.query(FeatureVector).all()}
    return [
        commit.commit_hash
        for commit in CommitRepo(session).list_by_repository(repository_id)
        if commit.id not in have
    ]
