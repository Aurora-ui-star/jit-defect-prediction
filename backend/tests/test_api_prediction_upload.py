"""CSV 提交清单预测接口测试。"""

from __future__ import annotations

from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN


class _FakeModel:
    def predict_proba(self, features, *, history=None):
        return [0.9 for _ in features]


def _csv(rows: list[str], *, columns: list[str] | None = None) -> str:
    header = ["commit_hash", *(columns or list(FEATURE_TO_COLUMN.values()))]
    return ",".join(header) + "\n" + "\n".join(rows) + "\n"


def _full_row(commit_hash: str, value: str = "1") -> str:
    return ",".join([commit_hash, *([value] * len(ALL_FEATURES))])


def _model(session, *, feature_set: str = "kamei14"):
    from app.models.model_run import ModelRun

    model = ModelRun(
        name="csv-logistic",
        model_type="logistic",
        feature_set=feature_set,
        repository_id=None,
        auc=0.8,
    )
    session.add(model)
    session.commit()
    return model


def _upload(client, model_id: int, text: str):
    return client.post(
        "/api/v1/predictions/upload",
        data={"model_run_id": str(model_id)},
        files={"file": ("commits.csv", text.encode("utf-8"), "text/csv")},
    )


def test_predict_upload_returns_rows_and_high_risk(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_upload.load_model", lambda path: _FakeModel())

    response = _upload(
        client,
        model.id,
        _csv([_full_row("a" * 40), _full_row("b" * 40, "2")]),
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["model_run_id"] == model.id
    assert data["model_name"] == model.name
    assert data["predicted"] == 2
    assert data["skipped"] == 0
    assert data["high_risk"] == 2
    assert [row["commit_hash"] for row in data["rows"]] == ["a" * 40, "b" * 40]
    assert data["rows"][0]["risk_level"] == "HIGH"


def test_predict_upload_skips_invalid_rows(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")
    monkeypatch.setattr("app.services.prediction_upload.load_model", lambda path: _FakeModel())

    text = _csv(
        [
            _full_row("a" * 40),
            _full_row("b" * 40, ""),  # 特征缺失
            "short",  # 列数不足
        ]
    )
    response = _upload(client, model.id, text)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["predicted"] == 1
    assert data["skipped"] == 2


def test_predict_upload_requires_feature_columns(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session)
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")

    text = "commit_hash,f1_ns\n" + f"{'a' * 40},1\n"
    response = _upload(client, model.id, text)

    assert response.status_code == 400
    assert response.json()["code"] == "PREDICTION_UPLOAD_INVALID"
    assert "缺少列" in response.json()["message"]


def test_predict_upload_rejects_semantic_model(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))
    model = _model(session, feature_set="kamei14+semantic")
    (tmp_path / f"{model.id}.pkl").write_bytes(b"model")

    response = _upload(client, model.id, _csv([_full_row("a" * 40)]))

    assert response.status_code == 400
    assert response.json()["code"] == "FEATURE_SET_MISMATCH"


def test_predict_upload_missing_model(client, session, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("JIT_MODELS_DIR", str(tmp_path))

    response = _upload(client, 9999, _csv([_full_row("a" * 40)]))

    assert response.status_code == 404
    assert response.json()["code"] == "MODEL_RUN_NOT_FOUND"
