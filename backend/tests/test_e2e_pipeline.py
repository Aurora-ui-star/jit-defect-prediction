"""核心端到端集成测试（任务 10.1）。

用**真实临时 git 仓库**串起主线：仓库接入 → 提交解析 → 特征计算 → 概率预测
→ 风险列表 → 提交详情，全程只经过公开接口与服务入口，不 mock 业务逻辑。

与其它测试的分工：
- `test_offline_ingest.py` 测解析编排的细节（截断、幂等、状态流转）
- `test_service_*.py` 测服务层行为
- 本文件只关心**链路能不能走通**：每一环的输出能否被下一环消费。

为什么用真实 git 仓库而不是造数据库行：造行只能验证接口读得对，
验证不了「解析出来的提交能否算出特征」这种跨模块契约。真实仓库能暴露
列名不一致、时间格式不一致等造行时会被无意抹平的接缝问题。
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import TaskStatus
from app.offline import GitRepo, run_ingestion
from app.offline.features import ALL_FEATURES, commit_features
from app.offline.persist import save_features
from app.repositories import CommitRepo, RepositoryRepo

URL = "https://github.com/example/e2e"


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
        "GIT_AUTHOR_NAME": "测试",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "测试",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def git_repo(tmp_path: Path) -> Path:
    """构造一个有 6 次提交的样例仓库，含缺陷修复与功能提交。"""
    path = tmp_path / "e2e"
    path.mkdir()
    _git(path, "init", "-q")

    base = datetime(2026, 1, 1, 10, 0, 0)
    plan = [
        ("feat: 初始化模块", "app.py", 3),
        ("fix: 修复空指针", "app.py", 5),
        ("feat: 新增配置", "config.py", 4),
        ("fix: 修正编码问题", "config.py", 6),
        ("docs: 补充说明", "README.md", 2),
        ("fix: 处理边界条件", "app.py", 8),
    ]
    for index, (message, filename, lines) in enumerate(plan):
        when = (base + timedelta(days=index)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        (path / filename).write_text(
            "\n".join(f"line{i}" for i in range(lines)) + "\n", encoding="utf-8"
        )
        _git(path, "add", "-A")
        _commit(path, message, when)
    return path


def _seed_repository(session: Session, *, max_commits: int = 2000):
    repository = RepositoryRepo(session).upsert(URL, max_commits=max_commits)
    session.commit()
    return repository


def _activate_model(session: Session, name: str = "e2e-rf") -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="random_forest",
        auc=0.8,
        is_active=True,
    )
    session.add(model)
    session.commit()
    return model


def _write_predictions(session: Session, repository_id: int, model: ModelRun) -> None:
    """按提交顺序给出递减的缺陷概率，模拟一次完整的预测回写。"""
    commits = CommitRepo(session).list_by_repository(repository_id)
    total = len(commits)
    for index, commit in enumerate(commits):
        probability = round(0.9 - index * (0.8 / max(total, 1)), 6)
        level = (
            RiskLevel.HIGH.value
            if probability >= 0.7
            else RiskLevel.MEDIUM.value
            if probability >= 0.3
            else RiskLevel.LOW.value
        )
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=probability,
                risk_level=level,
                top_factors=[
                    {
                        "feature": "NF 修改文件数",
                        "value": commit.files_changed,
                        "contribution": 0.5,
                        "description": "修改文件数偏多",
                    }
                ]
                if index == 0
                else None,
            )
        )
    session.commit()


# ---------------------------------------------------------------- 链路主路径


def test_full_pipeline_from_ingestion_to_commit_detail(
    client, session: Session, git_repo: Path
) -> None:
    """主线：接入 → 解析 → 特征 → 预测 → 风险列表 → 提交详情。

    每一步都断言「上一环的产物被下一环正确消费」，并最终校验接口返回。
    """
    # 1) 仓库接入（API-01）——接口建仓、状态 QUEUED
    created = client.post("/api/v1/repositories", json={"url": URL})
    assert created.status_code == 201
    repository_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == TaskStatus.QUEUED.value

    # 2) 提交解析（离线层）——真实 git 仓库落库，状态推到 DONE
    repository = RepositoryRepo(session).get(repository_id)
    assert repository is not None
    result = run_ingestion(session, repository, git_repo)
    assert result.parsed == 6
    assert repository.status == TaskStatus.DONE.value
    commits = CommitRepo(session).list_by_repository(repository_id)
    assert len(commits) == 6
    # 解析出的提交带真实增删行数与变更文件数
    assert all(c.files_changed >= 1 for c in commits)
    assert sum(c.lines_added for c in commits) > 0

    # 3) 特征计算 —— 用真实 GitRepo 计算 Kamei 14 维并落库
    git = GitRepo(git_repo)
    for commit in commits:
        features = commit_features(git, commit.commit_hash)
        missing = [name for name in ALL_FEATURES if name not in features]
        assert not missing, f"特征缺失：{missing}"
        save_features(session, commit.id, features)

    # 4) 预测回写 —— 生效模型 + 提交概率
    model = _activate_model(session)
    _write_predictions(session, repository_id, model)

    # 5) 风险列表（API-03）——按概率降序返回全部 6 条
    listed = client.get(f"/api/v1/repositories/{repository_id}/predictions")
    assert listed.status_code == 200
    data = listed.json()["data"]
    assert data["total"] == 6
    assert data["model_run_id"] == model.id
    probabilities = [item["risk_probability"] for item in data["items"]]
    assert probabilities == sorted(probabilities, reverse=True)
    assert data["items"][0]["risk_level"] == RiskLevel.HIGH.value

    # 6) 提交详情（API-04）——14 维特征 + 风险因素，且哈希与列表一致
    top_hash = data["items"][0]["commit_hash"]
    detail = client.get(f"/api/v1/commits/{top_hash}")
    assert detail.status_code == 200
    detail_data = detail.json()["data"]
    assert detail_data["commit_hash"] == top_hash
    assert detail_data["risk_probability"] == pytest.approx(probabilities[0])
    assert len(detail_data["features"]) == 14
    assert detail_data["top_factors"]
    assert detail_data["top_factors"][0]["contribution"] == pytest.approx(0.5)


def test_pipeline_repository_list_reflects_progress(
    client, session: Session, git_repo: Path
) -> None:
    """链路中仓库列表（API-02）能反映真实进度：提交数与状态随解析推进。"""
    repository_id = client.post("/api/v1/repositories", json={"url": URL}).json()["data"]["id"]

    before = client.get("/api/v1/repositories").json()["data"]
    item_before = next(row for row in before["items"] if row["id"] == repository_id)
    assert item_before["commits"] == 0
    assert item_before["status"] == TaskStatus.QUEUED.value

    repository = RepositoryRepo(session).get(repository_id)
    run_ingestion(session, repository, git_repo)

    after = client.get("/api/v1/repositories").json()["data"]
    item_after = next(row for row in after["items"] if row["id"] == repository_id)
    assert item_after["commits"] == 6
    assert item_after["status"] == TaskStatus.DONE.value
    assert item_after["default_branch"]


def test_pipeline_features_are_consumable_by_training(session: Session, git_repo: Path) -> None:
    """特征计算的产物能直接喂给训练层——验证列名契约跨模块一致。"""
    from app.offline.samples import Sample
    from app.offline.training import training_data_from_samples

    repository = _seed_repository(session)
    run_ingestion(session, repository, git_repo)
    git = GitRepo(git_repo)

    samples: list[Sample] = []
    for commit in CommitRepo(session).list_by_repository(repository.id):
        features = commit_features(git, commit.commit_hash)
        samples.append(
            Sample(
                commit_hash=commit.commit_hash,
                committed_at=commit.committed_at,
                features=features,
                label=commit.id % 2 == 0,
            )
        )

    data = training_data_from_samples(samples)

    assert len(data) == 6
    assert all(len(row) == len(ALL_FEATURES) for row in data.features)
    assert data.commit_hashes == [sample.commit_hash for sample in samples]


def test_pipeline_sample_export_after_full_run(client, session: Session, git_repo: Path) -> None:
    """链路末端：算完特征后样本集导出可返回与提交数一致的行数。"""
    repository_id = client.post("/api/v1/repositories", json={"url": URL}).json()["data"]["id"]
    repository = RepositoryRepo(session).get(repository_id)
    run_ingestion(session, repository, git_repo)

    git = GitRepo(git_repo)
    for commit in CommitRepo(session).list_by_repository(repository_id):
        save_features(session, commit.id, commit_features(git, commit.commit_hash))

    response = client.get(f"/api/v1/repositories/{repository_id}/samples/export")

    assert response.status_code == 200
    assert response.headers["x-sample-count"] == "6"
    lines = response.text.strip().split("\n")
    assert len(lines) == 1 + 6  # 表头 + 6 行


def test_pipeline_trend_reflects_parsed_commits(client, session: Session, git_repo: Path) -> None:
    """链路末端：趋势接口能统计到解析出来的提交。"""
    repository_id = client.post("/api/v1/repositories", json={"url": URL}).json()["data"]["id"]
    repository = RepositoryRepo(session).get(repository_id)
    run_ingestion(session, repository, git_repo)

    response = client.get(f"/api/v1/repositories/{repository_id}/trend")

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["summary"]["total_commits"] == 6
    assert body["points"]


# ---------------------------------------------------------------- 链路幂等与可重入


def test_pipeline_rerun_is_idempotent(client, session: Session, git_repo: Path) -> None:
    """重跑解析不产生重复提交——链路要能被安全重试（对应 10.10 的可靠性地基）。"""
    repository_id = client.post("/api/v1/repositories", json={"url": URL}).json()["data"]["id"]
    repository = RepositoryRepo(session).get(repository_id)

    run_ingestion(session, repository, git_repo)
    first = CommitRepo(session).count_by_repository(repository_id)
    run_ingestion(session, repository, git_repo)
    second = CommitRepo(session).count_by_repository(repository_id)

    assert first == second == 6


def test_pipeline_rerun_does_not_duplicate_features(
    client, session: Session, git_repo: Path
) -> None:
    """重算特征按 commit_id 幂等覆盖，不产生第二行。"""
    from app.models.feature_vector import FeatureVector

    repository_id = client.post("/api/v1/repositories", json={"url": URL}).json()["data"]["id"]
    repository = RepositoryRepo(session).get(repository_id)
    run_ingestion(session, repository, git_repo)

    git = GitRepo(git_repo)
    for _ in range(2):
        for commit in CommitRepo(session).list_by_repository(repository_id):
            save_features(session, commit.id, commit_features(git, commit.commit_hash))

    stored = session.query(FeatureVector).count()
    assert stored == 6


# ---------------------------------------------------------------- 链路分段可验证


def test_pipeline_max_commits_limits_parsed_scope(session: Session, git_repo: Path) -> None:
    """接入时设的上限会真实限制解析范围，链路下游只看到最近 N 条。"""
    from app.repositories import RepositoryRepo as Repo

    repository = Repo(session).upsert(URL, max_commits=30)
    session.commit()

    from app.offline import parse_and_persist

    result = parse_and_persist(session, repository, git_repo, max_commits=3)

    assert result.parsed == 3
    assert result.total_available == 6
    assert result.truncated is True


def test_pipeline_empty_repository_has_zero_commits(session: Session) -> None:
    """未解析的仓库在链路上体现为零提交，而不是报错。"""
    repository = _seed_repository(session)

    assert CommitRepo(session).count_by_repository(repository.id) == 0
