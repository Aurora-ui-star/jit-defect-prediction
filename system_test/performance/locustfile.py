"""Locust 负载脚本：JIT 缺陷预测系统核心接口（系统测试 L1 层）。

运行方式（需先启动系统测试后端 8001）：

    set JIT_SYSTEST_TOKEN=<token>
    .venv\\Scripts\\python.exe -m locust -f system_test/performance/locustfile.py ^
        --host http://127.0.0.1:8001 --headless -u 30 -r 5 -t 5m ^
        --csv system_test/performance/results/l1_u30 --html system_test/performance/results/l1_u30.html

说明：
- token 从 `data/systest/token.txt` 读取，避免把登录压测混进业务接口统计；
- 每条任务对应一个真实页面动作，权重按使用频率设定；
- 仓库 id 默认为 1，可用环境变量 JIT_SYSTEST_REPO 覆盖。
"""

from __future__ import annotations

import os
import random
from pathlib import Path

from locust import HttpUser, between, task

TOKEN_FILE = Path(__file__).resolve().parents[2] / "data" / "systest" / "token.txt"


def load_token() -> str:
    token = os.environ.get("JIT_SYSTEST_TOKEN", "").strip()
    if token:
        return token
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text(encoding="ascii").strip()
    raise RuntimeError("缺少 token：请设置 JIT_SYSTEST_TOKEN 或先生成 data/systest/token.txt")


class JitUser(HttpUser):
    """模拟一位在控制台里反复审查提交的开发者。"""

    wait_time = between(1, 3)

    def on_start(self) -> None:
        self.token = load_token()
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.repo_id = int(os.environ.get("JIT_SYSTEST_REPO", "3"))
        self.commit_hashes: list[str] = []
        self._warm_up()

    def _warm_up(self) -> None:
        """预取一页风险提交，后续提交详情用真实 hash。"""

        response = self.client.get(
            f"/api/v1/repositories/{self.repo_id}/predictions",
            params={"page": 1, "size": 20},
            headers=self.headers,
            name="/api/v1/repositories/{id}/predictions [warmup]",
        )
        if response.status_code != 200:
            return
        data = response.json().get("data") or {}
        self.commit_hashes = [item["commit_hash"] for item in data.get("items") or []]

    # ---- 读多写少的日常操作 ----

    @task(20)
    def risk_list(self) -> None:
        self.client.get(
            f"/api/v1/repositories/{self.repo_id}/predictions",
            params={"page": 1, "size": 20, "sort": "risk_desc"},
            headers=self.headers,
            name="/api/v1/repositories/{id}/predictions",
        )

    @task(6)
    def risk_list_filtered(self) -> None:
        self.client.get(
            f"/api/v1/repositories/{self.repo_id}/predictions",
            params={"page": 1, "size": 20, "risk_level": "HIGH"},
            headers=self.headers,
            name="/api/v1/repositories/{id}/predictions?risk_level",
        )

    @task(8)
    def repository_list(self) -> None:
        self.client.get("/api/v1/repositories", params={"page": 1, "size": 20}, headers=self.headers)

    @task(5)
    def repository_detail(self) -> None:
        self.client.get(f"/api/v1/repositories/{self.repo_id}", headers=self.headers)

    @task(7)
    def sample_stats(self) -> None:
        self.client.get(f"/api/v1/repositories/{self.repo_id}/sample-stats", headers=self.headers)

    @task(5)
    def sample_page(self) -> None:
        self.client.get(
            f"/api/v1/repositories/{self.repo_id}/samples",
            params={"page": 1, "size": 20},
            headers=self.headers,
            name="/api/v1/repositories/{id}/samples",
        )

    @task(6)
    def commit_detail(self) -> None:
        if not self.commit_hashes:
            return
        commit_hash = random.choice(self.commit_hashes)
        self.client.get(f"/api/v1/commits/{commit_hash}", headers=self.headers, name="/api/v1/commits/{hash}")

    @task(4)
    def commit_szz(self) -> None:
        if not self.commit_hashes:
            return
        commit_hash = random.choice(self.commit_hashes)
        self.client.get(
            f"/api/v1/commits/{commit_hash}/szz",
            headers=self.headers,
            name="/api/v1/commits/{hash}/szz",
        )

    @task(5)
    def trend(self) -> None:
        self.client.get(
            f"/api/v1/repositories/{self.repo_id}/trend",
            params={"granularity": "month", "window": 12},
            headers=self.headers,
            name="/api/v1/repositories/{id}/trend",
        )

    @task(3)
    def risk_distribution(self) -> None:
        self.client.get(f"/api/v1/repositories/{self.repo_id}/risk-distribution", headers=self.headers)

    @task(4)
    def feature_distribution(self) -> None:
        self.client.get(
            f"/api/v1/repositories/{self.repo_id}/feature-distribution",
            params={"stage": "after", "feature": "f5_la"},
            headers=self.headers,
            name="/api/v1/repositories/{id}/feature-distribution",
        )

    @task(6)
    def model_list(self) -> None:
        self.client.get(
            "/api/v1/models",
            params={"feature_set": "kamei14"},
            headers=self.headers,
            name="/api/v1/models",
        )

    @task(3)
    def evaluation_page(self) -> None:
        self.client.get(
            "/api/v1/models",
            params={"metrics": "auc,f1,precision,mcc"},
            headers=self.headers,
            name="/api/v1/models?metrics",
        )

    @task(3)
    def export_predictions_csv(self) -> None:
        self.client.get(
            f"/api/v1/repositories/{self.repo_id}/predictions/export",
            headers=self.headers,
            name="/api/v1/repositories/{id}/predictions/export",
        )

    @task(2)
    def audit_log(self) -> None:
        self.client.get("/api/v1/audit-logs", params={"page": 1, "size": 20}, headers=self.headers)

    @task(2)
    def me(self) -> None:
        self.client.get("/api/v1/auth/me", headers=self.headers)
