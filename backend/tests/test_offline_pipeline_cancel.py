"""分析管线与 worker 的取消行为测试。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.offline import pipeline, worker


def _repository(session: Session) -> Repository:
    repository = Repository(url="https://github.com/demo/pipeline-cancel", status="RUNNING")
    session.add(repository)
    session.commit()
    return repository


def test_pipeline_stops_after_cancel(session: Session, tmp_path, monkeypatch) -> None:
    repository = _repository(session)
    executed: list[str] = []

    def first_step(context) -> None:
        executed.append("first")
        context.repository.status = "CANCELED"
        context.session.commit()

    def second_step(context) -> None:  # pragma: no cover - 不应被执行
        executed.append("second")

    monkeypatch.setattr(
        pipeline,
        "default_steps",
        lambda config: [
            pipeline.PipelineStep("FAKE1", True, first_step),
            pipeline.PipelineStep("FAKE2", True, second_step),
        ],
    )

    try:
        pipeline.run_pipeline(session, repository, tmp_path)
    except pipeline.PipelineCancelled:
        pass
    else:  # pragma: no cover - 必须抛出取消异常
        raise AssertionError("取消后应抛出 PipelineCancelled")

    assert executed == ["first"]
    session.expire_all()
    assert session.get(Repository, repository.id).status == "CANCELED"


def test_worker_returns_canceled_status(session: Session, tmp_path, monkeypatch) -> None:
    repository = _repository(session)
    repository.status = "QUEUED"
    session.commit()

    monkeypatch.setattr(worker, "clone_repository", lambda url, target: None)
    monkeypatch.setattr(
        worker,
        "run_pipeline",
        lambda *args, **kwargs: (_ for _ in ()).throw(pipeline.PipelineCancelled()),
    )

    result = worker.run_once(session, work_dir=tmp_path)

    assert result is not None
    assert result.repository_id == repository.id
    assert result.status == "CANCELED"
