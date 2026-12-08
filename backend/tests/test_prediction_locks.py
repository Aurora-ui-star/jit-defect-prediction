"""预测串行化与清理安全（P3）。

覆盖两件事：
1. 同一仓库的写锁互斥，异常时也能释放；
2. 模型清理先提交数据库、再删产物文件。
"""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.models.repository import Repository, TaskStatus
from app.models.user import User
from app.services import model_cleanup
from app.services.locks import repository_lock


def _repository(session: Session) -> Repository:
    user = User(username="lock-user", password_hash="x", display_name="lock")
    session.add(user)
    session.flush()
    repository = Repository(
        owner_id=user.id, url="https://github.com/x/y", status=TaskStatus.DONE.value
    )
    session.add(repository)
    session.commit()
    return repository


def test_repository_lock_serializes_writers() -> None:
    """第二个获取者要等第一个释放，持锁时间约等于睡眠时间。"""

    class _Session:
        def get_bind(self):  # noqa: ANN001 - 只用到方言名
            class _Dialect:
                name = "sqlite"

            class _Bind:
                dialect = _Dialect()

            return _Bind()

    session = _Session()  # type: ignore[assignment]
    held = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with repository_lock(session, 42):  # type: ignore[arg-type]
            held.set()
            release.wait(timeout=2)

    worker = threading.Thread(target=holder, daemon=True)
    worker.start()
    assert held.wait(timeout=2)

    started = time.monotonic()
    timer = threading.Timer(0.2, release.set)
    timer.start()
    with repository_lock(session, 42):  # type: ignore[arg-type]
        waited = time.monotonic() - started
    timer.cancel()
    worker.join(timeout=2)

    assert waited >= 0.15


def test_repository_lock_releases_after_exception() -> None:
    """锁在异常路径也要释放，否则后续请求会永远卡住。"""

    class _Session:
        def get_bind(self):  # noqa: ANN001
            class _Dialect:
                name = "sqlite"

            class _Bind:
                dialect = _Dialect()

            return _Bind()

    session = _Session()  # type: ignore[assignment]
    with pytest.raises(RuntimeError), repository_lock(session, 7):  # type: ignore[arg-type]
        raise RuntimeError("boom")

    with repository_lock(session, 7):  # type: ignore[arg-type]
        pass


def test_prune_removes_rows_and_artifacts(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """清理：删掉多余的模型行，产物文件也随提交后一起删。"""
    monkeypatch.setattr(model_cleanup, "models_dir", lambda: tmp_path)
    repository = _repository(session)
    now = datetime.now(UTC).replace(tzinfo=None)
    models: list[ModelRun] = []
    # 保留的三类各占一个：生效模型 0.5、最新一批最优 0.7、历史最优 0.9；
    # 0.6 不属于任何一类，应被清掉。
    plan = ((0.5, True), (0.9, False), (0.6, False), (0.7, False))
    for index, (auc, active) in enumerate(plan):
        run = ModelRun(
            name=f"logistic-{index}",
            model_type="logistic",
            feature_set=FeatureSet.KAMEI14.value,
            repository_id=repository.id,
            batch_id=f"batch-{index}",
            auc=auc,
            is_active=active,
            status="DONE",
            trained_at=now - timedelta(days=3 - index),
        )
        session.add(run)
        models.append(run)
    session.commit()
    for run in models:
        (tmp_path / f"{run.id}.pkl").write_text("binary", encoding="utf-8")

    removed = model_cleanup.prune_models(session)

    assert removed == 1
    session.expire_all()
    survivors = [run for run in models if session.get(ModelRun, run.id).deleted_at is None]
    gone = [run for run in models if session.get(ModelRun, run.id).deleted_at is not None]
    assert len(survivors) == 3
    assert len(gone) == 1
    for run in survivors:
        assert (tmp_path / f"{run.id}.pkl").exists()
    assert not (tmp_path / f"{gone[0].id}.pkl").exists()
