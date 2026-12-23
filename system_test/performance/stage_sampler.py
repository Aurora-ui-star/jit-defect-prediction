"""轮询某仓库的分析阶段，落成 CSV，用于统计各阶段耗时。

用法：python stage_sampler.py <repository_id> <输出csv> [间隔秒]
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOKEN = Path(r"E:\软件开发实训\data\systest\token.txt").read_text(encoding="ascii").strip()
BASE = "http://127.0.0.1:8001/api/v1"


def fetch(repository_id: int) -> dict:
    request = urllib.request.Request(
        f"{BASE}/repositories/{repository_id}",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def main() -> None:
    repository_id = int(sys.argv[1])
    target = Path(sys.argv[2])
    interval = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "status", "stage", "progress_done", "progress_total", "commits"])
        finished_at: float | None = None
        while True:
            data = fetch(repository_id)
            status = data.get("status")
            writer.writerow(
                [
                    datetime.now().isoformat(timespec="seconds"),
                    status,
                    data.get("stage") or "",
                    data.get("progress_done") or 0,
                    data.get("progress_total") or 0,
                    data.get("commit_count") or 0,
                ]
            )
            handle.flush()
            if status in {"DONE", "FAILED"}:
                finished_at = finished_at or time.time()
                if time.time() - finished_at > 5:
                    break
            time.sleep(interval)


if __name__ == "__main__":
    main()
