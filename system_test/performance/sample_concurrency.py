"""并发接入（D）采样器：每 3 秒记录所有仓库的阶段与进度，直到全部结束。"""

from __future__ import annotations

import csv
import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOKEN = Path(r"E:\软件开发实训\data\systest\token.txt").read_text(encoding="ascii").strip()
BASE = "http://127.0.0.1:8001/api/v1"
OUT = Path(r"E:\软件开发实训\data\systest\stages_D.csv")
DEADLINE = time.time() + 60 * 45


def api(path: str) -> dict:
    request = urllib.request.Request(
        BASE + path, headers={"Authorization": f"Bearer {TOKEN}"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def main() -> None:
    started_at = datetime.now().isoformat(timespec="seconds")
    rows: list[dict] = []
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["ts", "repository_id", "name", "status", "stage", "done", "total"],
        )
        writer.writeheader()
        while time.time() < DEADLINE:
            payload = api("/repositories?page=1&size=100")
            items = payload.get("items") or []
            active = 0
            for repo in items:
                status = repo.get("status")
                if status in {"QUEUED", "RUNNING"}:
                    active += 1
                if repo.get("id", 0) < 4:
                    continue
                row = {
                    "ts": datetime.now().isoformat(timespec="seconds"),
                    "repository_id": repo["id"],
                    "name": repo.get("name"),
                    "status": status,
                    "stage": repo.get("stage") or "",
                    "done": repo.get("progress_done") or 0,
                    "total": repo.get("progress_total") or 0,
                }
                rows.append(row)
                writer.writerow(row)
            handle.flush()
            print("[sample]", datetime.now().strftime("%H:%M:%S"), "active=", active, flush=True)
            if active == 0 and len(rows) > 0 and time.time() - started_at_ts() > 60:
                break
            time.sleep(3)
    print("[sample] finished, rows=", len(rows), flush=True)


_RUN_START = time.time()


def started_at_ts() -> float:
    return _RUN_START


if __name__ == "__main__":
    main()
