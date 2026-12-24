"""接口级证据：三种特征集仓库接入、列表、样本、清洗、导出与语义模型预测。"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "backend"))

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.security import create_token, hash_password
from app.db.base import Base
from app.db.session import build_engine, get_db
from app.main import create_app
from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES, FeatureVector
from app.models.model_run import ModelRun
from app.models.repository import Repository
from app.models.user import User

MEMORY_URL = "sqlite+pysqlite:///:memory:"


def main() -> dict:
    models_dir = Path(__file__).resolve().parent / "verify-models"
    models_dir.mkdir(parents=True, exist_ok=True)
    os.environ["JIT_MODELS_DIR"] = str(models_dir)

    from app.core.config import Settings

    engine = build_engine(Settings(database_url=MEMORY_URL))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    with factory() as db:
        user = User(
            username="verify",
            password_hash=hash_password("verify-password"),
            display_name="验证用户",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_token(user.id)
        user_id = user.id

    evidence: dict = {}
    with TestClient(app) as client:
        client.headers["Authorization"] = f"Bearer {token}"

        r = client.post(
            "/api/v1/repositories",
            json={
                "url": "https://github.com/verify/semantic-only",
                "max_commits": 100,
                "feature_sets": ["semantic"],
            },
        )
        assert r.status_code in (200, 201), r.text
        semantic_repo = r.json()["data"]
        evidence["create_semantic_repo"] = {
            "id": semantic_repo["id"],
            "feature_sets": semantic_repo["feature_sets"],
        }
        assert semantic_repo["feature_sets"] == ["semantic"]

        r = client.post(
            "/api/v1/repositories",
            json={"url": "https://github.com/verify/semantic-only", "max_commits": 100},
        )
        assert r.status_code in (200, 201), r.text
        reuse = r.json()["data"]
        evidence["reuse_preserves_feature_sets"] = reuse["feature_sets"]
        assert reuse["feature_sets"] == ["semantic"]

        with factory() as db:
            repo = db.get(Repository, semantic_repo["id"])
            repo.owner_id = user_id
            commits = []
            for index in range(2):
                commit = Commit(
                    repository_id=repo.id,
                    commit_hash=f"{index + 1:040x}",
                    author="verify",
                    committed_at=datetime(2026, 6, index + 1),
                    is_defect_introducing=index % 2 == 0,
                )
                db.add(commit)
                db.flush()
                db.add(
                    FeatureVector(
                        commit_id=commit.id,
                        feature_set="semantic",
                        semantic_vector=[0.1, 0.2, 0.3, 0.4],
                    )
                )
                commits.append(commit.id)
            db.commit()

        stats = client.get(
            f"/api/v1/repositories/{semantic_repo['id']}/sample-stats",
            params={"feature_set": "semantic"},
        ).json()["data"]
        evidence["semantic_stats"] = stats
        assert stats["total"] == 2 and stats["feature_set"] == "semantic"

        samples = client.get(
            f"/api/v1/repositories/{semantic_repo['id']}/samples",
            params={"feature_set": "semantic"},
        ).json()["data"]
        assert samples["feature_set"] == "semantic"
        assert samples["items"][0]["semantic_vector"] == [0.1, 0.2, 0.3, 0.4]
        evidence["semantic_samples"] = [
            {
                "commit": item["commit_hash"][:8],
                "feature_set": item["feature_set"],
                "semantic_dim": len(item["semantic_vector"]),
                "features_keys": sorted(item["features"].keys()),
            }
            for item in samples["items"]
        ]

        dist = client.get(
            f"/api/v1/repositories/{semantic_repo['id']}/feature-distribution",
            params={"feature": "s0", "stage": "before", "feature_set": "semantic"},
        ).json()["data"]
        evidence["semantic_distribution"] = {
            "available": dist["available"],
            "feature_set": dist["feature_set"],
            "bins": dist["bins"],
        }
        assert dist["available"] is True and dist["feature_set"] == "semantic"

        export = client.get(
            f"/api/v1/repositories/{semantic_repo['id']}/samples/export",
            params={"feature_set": "semantic"},
        )
        assert export.status_code == 200, export.text
        header = export.text.splitlines()[0].split(",")
        evidence["semantic_export"] = {"columns": header, "rows": export.headers.get("X-Sample-Count")}
        assert "s0" in header and "s3" in header and "f1_ns" not in header
        assert header[-1] == "feature_set"

        clean = client.post(
            f"/api/v1/repositories/{semantic_repo['id']}/clean",
            json={"steps": ["dedupe"], "feature_set": "semantic"},
        ).json()["data"]
        evidence["semantic_clean"] = clean
        assert clean["feature_set"] == "semantic" and clean["after"]["total"] == 1

        model_id = None
        with factory() as db:
            model = ModelRun(
                name="verify-semantic-model",
                model_type="logistic",
                feature_set="semantic",
                auc=0.8,
                f1=0.7,
                precision=0.7,
                mcc=0.5,
                status="DONE",
                repository_id=semantic_repo["id"],
                owner_id=user_id,
                is_active=True,
            )
            db.add(model)
            db.commit()
            db.refresh(model)
            model_id = model.id
            (models_dir / f"{model_id}.pkl").write_bytes(b"verify")

        import app.services.prediction_run as prediction_run

        class FakeModel:
            def predict_proba(self, features, history=None):
                return [0.62 for _ in features]

        original_loader = prediction_run.load_model
        prediction_run.load_model = lambda path: FakeModel()  # type: ignore[method-assign]
        try:
            run = client.post(
                "/api/v1/predictions/run",
                json={"model_run_id": model_id, "repository_id": semantic_repo["id"]},
            )
            assert run.status_code == 200, run.text
            evidence["semantic_prediction"] = {
                "model_feature_set": run.json()["data"].get("feature_set"),
                "predicted": run.json()["data"].get("predicted"),
                "skipped": run.json()["data"].get("skipped"),
            }
            assert run.json()["data"].get("predicted", 0) >= 1
        finally:
            prediction_run.load_model = original_loader

        r = client.post(
            "/api/v1/repositories",
            json={
                "url": "https://github.com/verify/combo-repo",
                "max_commits": 100,
                "feature_sets": ["kamei14", "semantic"],
            },
        )
        assert r.status_code in (200, 201), r.text
        combo = r.json()["data"]
        assert combo["feature_sets"] == ["kamei14", "semantic"]
        evidence["create_combo_repo"] = combo["feature_sets"]

        with factory() as db:
            repo2 = db.get(Repository, combo["id"])
            repo2.owner_id = user_id
            commit = Commit(
                repository_id=repo2.id,
                commit_hash="9" * 40,
                author="verify",
                committed_at=datetime(2026, 7, 1),
                is_defect_introducing=True,
            )
            db.add(commit)
            db.flush()
            session = db
            kwargs = {name: 1.0 for name in FEATURE_NAMES}
            db.add(
                FeatureVector(
                    commit_id=commit.id,
                    feature_set="kamei14+semantic",
                    semantic_vector=[0.5, 0.25],
                    **kwargs,
                )
            )
            db.commit()

        combo_export = client.get(
            f"/api/v1/repositories/{combo['id']}/samples/export",
            params={"feature_set": "kamei14+semantic"},
        )
        assert combo_export.status_code == 200, combo_export.text
        combo_header = combo_export.text.splitlines()[0].split(",")
        evidence["combo_export"] = {
            "columns_head": combo_header[:8],
            "columns_tail": combo_header[-6:],
        }
        assert "f1_ns" in combo_header and "s0" in combo_header and "s1" in combo_header
        assert combo_header[-1] == "feature_set"

    evidence["backend_python"] = sys.version.split()[0]
    print(json.dumps(evidence, ensure_ascii=False, indent=2, default=str))
    return evidence


if __name__ == "__main__":
    main()

