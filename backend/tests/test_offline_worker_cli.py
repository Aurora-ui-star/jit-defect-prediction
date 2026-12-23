"""worker 命令行开关测试（任务 11.11）。

只验证参数解析与透传，不触碰数据库：`run_once` 与恢复步骤都被替换掉。
语义编码器按仓库特征集懒加载，启动时不应构造。
"""

from __future__ import annotations

import pytest

from app.offline import worker


@pytest.fixture()
def captured(monkeypatch: pytest.MonkeyPatch) -> dict:
    state: dict = {}

    def fake_run_once(session, *, work_dir=None, config=None, encoder=None):
        state["config"] = config
        state["encoder"] = encoder
        return None

    monkeypatch.setattr(worker, "run_once", fake_run_once)
    monkeypatch.setattr(worker, "recover_interrupted_tasks", lambda session: 0)
    return state


def test_semantic_is_allowed_by_default_but_not_loaded_at_startup(
    captured: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected():
        raise AssertionError("语义编码器应在语义任务执行时才加载")

    monkeypatch.setattr(worker, "_build_encoder", unexpected)

    assert worker.main(["--once"]) == 1

    assert captured["config"] is not None
    assert captured["config"].semantic is True
    assert captured["config"].allow_semantic is True
    assert captured["encoder"] is None


def test_no_semantic_flag_disables_stage(captured: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected():
        raise AssertionError("禁用语义时不应构造编码器")

    monkeypatch.setattr(worker, "_build_encoder", unexpected)

    assert worker.main(["--once", "--no-semantic"]) == 1

    assert captured["config"].semantic is False
    assert captured["config"].allow_semantic is False
    assert captured["encoder"] is None


def test_missing_model_does_not_block_worker_startup(
    captured: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """模型不可用时启动仍应成功；只有真正执行语义仓库时才会失败。"""

    def boom():
        raise RuntimeError("模型不可用")

    monkeypatch.setattr(worker, "_build_encoder", boom)

    assert worker.main(["--once"]) == 1

    assert captured["config"].allow_semantic is True
    assert captured["encoder"] is None
