"""worker 命令行开关测试（任务 11.11）。

只验证参数解析与透传，不触碰数据库：`run_once` 与恢复步骤都被替换掉。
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


def test_semantic_is_on_by_default(captured: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "_build_encoder", lambda: "FAKE-ENCODER")

    assert worker.main(["--once"]) == 1

    assert captured["config"] is not None
    assert captured["config"].semantic is True
    assert captured["encoder"] == "FAKE-ENCODER"


def test_no_semantic_flag_disables_stage(captured: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "_build_encoder", lambda: "FAKE-ENCODER")

    assert worker.main(["--once", "--no-semantic"]) == 1

    assert captured["config"].semantic is False
    assert captured["encoder"] is None


def test_missing_model_falls_back_to_expert_features(
    captured: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """没下模型的人不应被报错拦住：自动回退到只有 14 维特征。"""

    def boom():
        raise RuntimeError("模型不可用")

    monkeypatch.setattr(worker, "_build_encoder", boom)

    assert worker.main(["--once"]) == 1

    assert captured["config"].semantic is False
    assert captured["encoder"] is None
