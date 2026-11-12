"""API-04 修复建议字段测试（任务 7.14）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.repositories import RepositoryRepo
from app.services.fix_suggestions import DISCLAIMER, UNAVAILABLE

URL = "https://github.com/apache/activemq"
HASH = "a" * 40

TOP_FACTORS = [
    {"feature": "NF 修改文件数", "value": 4, "contribution": 0.4, "description": "x"},
    {"feature": "LA 新增代码行数", "value": 30, "contribution": 0.2, "description": "x"},
]


def _seed(session: Session, *, top_factors: list[dict], level: str = "HIGH") -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    model = ModelRun(name="logistic", model_type="logistic", auc=0.8, is_active=True)
    session.add(model)
    session.commit()

    commit = Commit(
        repository_id=repository.id,
        commit_hash=HASH,
        author="tester",
        committed_at=datetime(2026, 1, 1),
    )
    session.add(commit)
    session.flush()

    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=0.9 if level == "HIGH" else 0.4,
            risk_level=level,
            top_factors=top_factors,
        )
    )
    session.commit()


def test_high_risk_detail_includes_traceable_suggestions(client, session: Session) -> None:
    _seed(session, top_factors=TOP_FACTORS)

    data = client.get(f"/api/v1/commits/{HASH}").json()["data"]

    assert data["fix_suggestion_note"] is None
    assert data["fix_suggestion_disclaimer"] == DISCLAIMER
    assert len(data["fix_suggestions"]) == 2
    labels = {item["feature"] for item in data["top_factors"]}
    for suggestion in data["fix_suggestions"]:
        assert suggestion["suggestion"]
        assert suggestion["risk_factors"]
        assert set(suggestion["risk_factors"]) <= labels


def test_non_high_risk_detail_has_no_suggestions(client, session: Session) -> None:
    _seed(session, top_factors=TOP_FACTORS, level="MEDIUM")

    data = client.get(f"/api/v1/commits/{HASH}").json()["data"]

    assert data["fix_suggestions"] == []
    assert "高风险" in data["fix_suggestion_note"]


def test_high_risk_without_attribution_has_no_suggestions(client, session: Session) -> None:
    _seed(session, top_factors=[])

    data = client.get(f"/api/v1/commits/{HASH}").json()["data"]

    assert data["fix_suggestions"] == []
    assert data["fix_suggestion_note"] == UNAVAILABLE


def test_high_risk_detail_uses_llm_when_enabled(client, session: Session, monkeypatch) -> None:
    """开启大模型后走模型建议，并用「AI 生成」的免责说明。"""
    from app.core.config import Settings
    from app.services import fix_suggestions

    _seed(session, top_factors=TOP_FACTORS)
    settings = Settings(
        llm_enabled=True,
        llm_base_url="http://example.test/v1",
        llm_model="test-model",
    )
    monkeypatch.setattr(fix_suggestions, "get_settings", lambda: settings)
    monkeypatch.setattr(
        fix_suggestions,
        "_call_llm",
        lambda prompt, _settings: (
            '[{"suggestion": "为并发路径补测试", "risk_factors": ["NF 修改文件数"]}]'
        ),
    )

    data = client.get(f"/api/v1/commits/{HASH}").json()["data"]

    assert data["fix_suggestion_disclaimer"] == fix_suggestions.AI_DISCLAIMER
    assert data["fix_suggestions"] == [
        {"suggestion": "为并发路径补测试", "risk_factors": ["NF 修改文件数"]}
    ]


def test_template_path_is_used_when_llm_disabled(client, session: Session, monkeypatch) -> None:
    """开关关闭时不调用大模型，仍返回模板建议与模板免责说明。"""
    from app.services import fix_suggestions

    _seed(session, top_factors=TOP_FACTORS)
    called: list[str] = []
    monkeypatch.setattr(
        fix_suggestions,
        "_call_llm",
        lambda prompt, _settings: called.append(prompt) or "[]",
    )

    data = client.get(f"/api/v1/commits/{HASH}").json()["data"]

    assert called == []
    assert data["fix_suggestion_disclaimer"] == DISCLAIMER
    assert len(data["fix_suggestions"]) == 2
