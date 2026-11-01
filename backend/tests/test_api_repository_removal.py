"""仓库移除接口测试（DELETE /api/v1/repositories/{id}，任务 7.16 / 7.17）。

重点覆盖三件事：

1. **派生数据真的被删干净** —— SQLite 默认 `PRAGMA foreign_keys=0`，
   模型上的 `ondelete="CASCADE"` 在本环境不触发。只断言「仓库没了」是不够的，
   必须逐表核对，否则孤儿记录会在生产库（MySQL 级联生效）之外悄悄留下来。
2. **不误伤** —— 同一批提交/预测共用 model_run，删一个仓库不能影响另一个。
3. **边界** —— 不存在、分析中拒绝、无数据的仓库可删、删后可重新接入。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository, TaskStatus
from app.services.repository import remove_repository

URL = "https://github.com/apache/activemq"
OTHER_URL = "https://github.com/apache/lucene"


def _model(session: Session) -> ModelRun:
    """一个生效模型；prediction 必须挂 model_run。"""
    model = ModelRun(name="random_forest", model_type="random_forest", is_active=True)
    session.add(model)
    session.flush()
    return model


def _commit(session: Session, repository: Repository, suffix: str) -> Commit:
    """给仓库造一条提交。哈希取 40 位，与真实提交长度一致。"""
    commit = Commit(
        repository_id=repository.id,
        commit_hash=f"{suffix:0<40}",
        author="dev",
        committed_at=datetime(2026, 1, 1, 12, 0, 0),
        lines_added=10,
        lines_deleted=2,
        files_changed=1,
        modules=["core"],
    )
    session.add(commit)
    session.flush()
    return commit


def _seed_repository(
    session: Session,
    model: ModelRun,
    *,
    url: str = URL,
    status: str = TaskStatus.DONE.value,
    commits: int = 2,
) -> Repository:
    """造一个带完整派生数据（提交 + 特征 + 预测）的仓库。"""
    repository = Repository(url=url, status=status, max_commits=100)
    session.add(repository)
    session.flush()

    for index in range(commits):
        commit = _commit(session, repository, f"{url[-6:]}{index}")
        session.add(
            FeatureVector(
                commit_id=commit.id,
                feature_set=FeatureSet.KAMEI14.value,
                f1_ns=1,
                f2_nd=2,
                f3_nf=3,
                f4_entropy=0.5,
                f5_la=10,
                f6_ld=2,
                f7_lt=12,
                f8_fix=False,
                f9_ndev=1,
                f10_age=30.0,
                f11_sexp=100.0,
                f12_rexp=50.0,
                f13_exp=20.0,
                f14_nuc=1,
            )
        )
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=0.8,
                risk_level=RiskLevel.HIGH.value,
            )
        )
    session.flush()
    return repository


def _counts(session: Session, repository_id: int) -> tuple[int, int, int]:
    """返回该仓库名下的 (提交数, 特征数, 预测数)。"""
    commits = list(session.scalars(select(Commit.id).where(Commit.repository_id == repository_id)))
    if not commits:
        return 0, 0, 0
    features = session.scalars(
        select(FeatureVector.id).where(FeatureVector.commit_id.in_(commits))
    ).all()
    predictions = session.scalars(
        select(Prediction.id).where(Prediction.commit_id.in_(commits))
    ).all()
    return len(commits), len(features), len(predictions)


# ---------------------------------------------------------------- 正常删除


def test_delete_removes_repository_and_all_children(client, session: Session) -> None:
    """删除后仓库、提交、特征、预测四类记录都不存在。"""
    model = _model(session)
    repository = _seed_repository(session, model, commits=2)
    repository_id = repository.id
    session.commit()

    assert _counts(session, repository_id) == (2, 2, 2)

    response = client.delete(f"/api/v1/repositories/{repository_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["repository_id"] == repository_id
    assert body["data"]["url"] == URL
    # 响应要能让用户核对删了多少，而不是只说「成功」
    assert body["data"]["removed"] == {
        "commits": 2,
        "feature_vectors": 2,
        "predictions": 2,
    }

    session.expire_all()
    assert session.get(Repository, repository_id) is None
    assert _counts(session, repository_id) == (0, 0, 0)
    # 列表里也不该再出现
    listed = client.get("/api/v1/repositories").json()["data"]["items"]
    assert repository_id not in [item["id"] for item in listed]


def test_delete_does_not_touch_other_repository(client, session: Session) -> None:
    """删一个仓库不得动到另一个仓库的数据，也不得删掉共用的模型登记。"""
    model = _model(session)
    target = _seed_repository(session, model, url=URL, commits=2)
    keeper = _seed_repository(session, model, url=OTHER_URL, commits=3)
    target_id, keeper_id = target.id, keeper.id
    session.commit()

    client.delete(f"/api/v1/repositories/{target_id}")

    session.expire_all()
    assert session.get(Repository, keeper_id) is not None
    assert _counts(session, keeper_id) == (3, 3, 3)
    # model_run 是全局登记，不隶属单个仓库，必须留着
    assert session.get(ModelRun, model.id) is not None


def test_delete_repository_without_commits(client, session: Session) -> None:
    """没有提交的仓库（失败/排队中）也能删，计数为 0 而不是报错。"""
    repository = Repository(url=URL, status=TaskStatus.FAILED.value, max_commits=100)
    session.add(repository)
    session.commit()
    repository_id = repository.id

    body = client.delete(f"/api/v1/repositories/{repository_id}").json()

    assert body["code"] == 0
    assert body["data"]["removed"] == {
        "commits": 0,
        "feature_vectors": 0,
        "predictions": 0,
    }


# ---------------------------------------------------------------- 边界


def test_delete_missing_repository_returns_not_found(client) -> None:
    response = client.delete("/api/v1/repositories/999999")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_delete_running_repository_is_rejected(client, session: Session) -> None:
    """分析中的仓库拒绝删除，且**数据保持不变**。

    worker 此刻正在写这些表，删掉会让它写向已消失的行。
    断言「仍是 RUNNING 且数据还在」，避免实现里先删再检查。
    """
    model = _model(session)
    repository = _seed_repository(session, model, status=TaskStatus.RUNNING.value, commits=2)
    repository_id = repository.id
    session.commit()

    response = client.delete(f"/api/v1/repositories/{repository_id}")

    assert response.status_code == 409
    assert response.json()["code"] == "REPO_ALREADY_ANALYZING"

    session.expire_all()
    kept = session.get(Repository, repository_id)
    assert kept is not None
    assert kept.status == TaskStatus.RUNNING.value
    assert _counts(session, repository_id) == (2, 2, 2)


def test_deleted_repository_can_be_re_registered(client, session: Session) -> None:
    """删掉后能用同一地址重新接入，不会被历史记录挡住。

    url 上有唯一约束，若删除只删了子表而漏了主表，这条会直接撞唯一键。

    ⚠️ 刻意**不**断言新旧 id 不同：SQLite 与 MySQL 都可能复用刚被删掉的自增 id
    （这条用例里新记录拿到的仍是 1）。断言 id 变化会把实现细节当契约，
    真正该确认的是「接入成功且是干净的新任务」。
    """
    model = _model(session)
    repository = _seed_repository(session, model, commits=1)
    repository_id = repository.id
    session.commit()

    client.delete(f"/api/v1/repositories/{repository_id}")
    response = client.post("/api/v1/repositories", json={"url": URL, "max_commits": 500})

    assert response.status_code == 201
    created = response.json()["data"]
    assert created["url"] == URL
    assert created["status"] == "QUEUED"
    # 派生数据是全新的，不该继承被删那条仓库的提交
    session.expire_all()
    assert _counts(session, created["id"]) == (0, 0, 0)


# ---------------------------------------------------------------- 克隆目录清理（7.17）


def _fake_work_dir(tmp_path: Path, repository_id: int) -> Path:
    target = tmp_path / str(repository_id)
    (target / ".git").mkdir(parents=True)
    (target / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    return target


def test_delete_removes_clone_directory(
    client, session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """删除仓库时一并清掉本地克隆目录，避免残留几十上百 MB。

    端点不暴露 work_dir 参数，所以把 worker 的默认根目录指到临时目录。
    服务层是延迟导入 `DEFAULT_WORK_DIR` 的，改模块属性即可生效。
    """
    monkeypatch.setattr("app.offline.worker.DEFAULT_WORK_DIR", tmp_path)

    model = _model(session)
    repository = _seed_repository(session, model, commits=1)
    session.commit()
    target = _fake_work_dir(tmp_path, repository.id)

    body = client.delete(f"/api/v1/repositories/{repository.id}").json()

    assert body["data"]["work_dir_removed"] is True
    assert not target.exists()


def test_delete_tolerates_missing_clone_directory(session: Session, tmp_path: Path) -> None:
    """没有克隆目录时正常删除，`work_dir_removed` 为 False 而不是报错。"""
    model = _model(session)
    repository = _seed_repository(session, model, commits=1)
    session.commit()

    result = remove_repository(session, repository.id, work_dir=tmp_path)

    assert result.work_dir_removed is False
    assert session.get(Repository, repository.id) is None


def test_delete_survives_unremovable_clone_directory(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """目录删不掉时仍返回成功（数据已删），只把失败记进日志。

    报错会让用户以为删除没成功，从而重复操作；实际数据库已经干净了。
    """
    model = _model(session)
    repository = _seed_repository(session, model, commits=1)
    session.commit()
    repository_id = repository.id
    _fake_work_dir(tmp_path, repository_id)

    def _boom(*_args, **_kwargs):
        raise OSError("文件被占用")

    monkeypatch.setattr("app.services.repository.shutil.rmtree", _boom)

    result = remove_repository(session, repository_id, work_dir=tmp_path)

    assert result.work_dir_removed is False
    assert session.get(Repository, repository_id) is None
