"""后续批次驱动器：等上一批分析完成后，自动排队下一批并采样阶段耗时。

批次日程：
1. 等 repo2（httpie/cli 1500）完成；
2. 排队 repo3 = psf/requests，上限 3000；
3. 等 repo3 完成；
4. 把 repo1（loguru）上限提到 1000 重新排队，测“同仓增量再分析”；
5. 等 repo1 完成，输出汇总 JSON 到 data/systest/pipeline_runs.json。

用法：python system_test/performance/run_pipeline_batches.py
"""

from __future__ import annotations

import csv
import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(r"E:\软件开发实训")
TOKEN = (ROOT / "data" / "systest" / "token.txt").read_text(encoding="ascii").strip()
BASE = "http://127.0.0.1:8001/api/v1"
OUT_DIR = ROOT / "data" / "systest"
RESULT_FILE = OUT_DIR / "pipeline_runs.json"

import pymysql


def api_get(path: str) -> dict:
    request = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def api_post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def requeue(repository_id: int, max_commits: int) -> None:
    connection = pymysql.connect(host="127.0.0.1", user="jit", password="jit_dev_pwd", database="jit_systest", charset="utf8mb4")
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE repository SET max_commits=%s, status='QUEUED', stage=NULL, progress_done=0, "
                "progress_total=NULL, worker_id=NULL, lease_until=NULL, attempts=0 WHERE id=%s",
                (max_commits, repository_id),
            )
        connection.commit()
    finally:
        connection.close()


def wait_done(repository_id: int, timeout_seconds: int = 3600) -> dict:
    started = time.time()
    while time.time() - started < timeout_seconds:
        data = api_get(f"/repositories/{repository_id}")
        if data.get("status") in {"DONE", "FAILED"}:
            return data
        time.sleep(10)
    raise TimeoutError(f"仓库 {repository_id} 超时未完成")


def sample_until_done(repository_id: int, csv_path: Path, interval: float = 5.0) -> dict:
    """边等边采阶段样本，返回最终状态。"""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "status", "stage", "progress_done", "progress_total"])
        while time.time() - started < 7200:
            data = api_get(f"/repositories/{repository_id}")
            writer.writerow(
                [
                    datetime.now().isoformat(timespec="seconds"),
                    data.get("status"),
                    data.get("stage") or "",
                    data.get("progress_done") or 0,
                    data.get("progress_total") or 0,
                ]
            )
            handle.flush()
            if data.get("status") in {"DONE", "FAILED"}:
                return data
            time.sleep(interval)
    raise TimeoutError(f"仓库 {repository_id} 采样超时")


def main() -> None:
    runs: list[dict] = []

    print("[driver] 等待 repo2 完成 ...", flush=True)
    finished = wait_done(2)
    runs.append({"batch": "R2", "repository_id": 2, "status": finished.get("status"), "commits": finished.get("commit_count")})

    print("[driver] 排队 R3 = psf/requests (3000)", flush=True)
    created = api_post("/repositories", {"url": "https://github.com/psf/requests", "max_commits": 3000})
    repository_id = created["id"]
    runs.append({"batch": "R3", "repository_id": repository_id, "status": "QUEUED", "commits": 0})
    final = sample_until_done(repository_id, OUT_DIR / "r3_stages.csv")
    runs[-1].update({"status": final.get("status"), "commits": final.get("commit_count")})

    print("[driver] 排队 R4 = loguru 增量 500 -> 1000", flush=True)
    requeue(1, 1000)
    final = sample_until_done(1, OUT_DIR / "r4_stages.csv")
    runs.append({"batch": "R4", "repository_id": 1, "status": final.get("status"), "commits": final.get("commit_count")})

    RESULT_FILE.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[driver] 完成：", json.dumps(runs, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
