"""健康检查接口测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_returns_envelope(client: TestClient) -> None:
    resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["message"] == "ok"
    assert body["data"]["status"] == "ok"
    assert body["data"]["database"] == "ok"
    assert body["traceId"]


def test_unknown_route_returns_404(client: TestClient) -> None:
    resp = client.get("/api/v1/not-exist")

    assert resp.status_code == 404
