import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path

rows = list(csv.DictReader(Path(r"E:\软件开发实训\data\systest\stages_D.csv").open(encoding="utf-8")))
by_repo: dict[str, list[dict]] = defaultdict(list)
for row in rows:
    by_repo[row["repository_id"]].append(row)

print(f"采样点：{len(rows)} 条，仓库数：{len(by_repo)}")
for repo_id, items in sorted(by_repo.items(), key=lambda kv: int(kv[0])):
    first = items[0]["ts"]
    done = next((item["ts"] for item in items if item["status"] == "DONE"), items[-1]["ts"])
    start_run = next((item["ts"] for item in items if item["status"] == "RUNNING"), None)
    fmt = "%Y-%m-%dT%H:%M:%S"
    total = (datetime.strptime(done, fmt) - datetime.strptime(first, fmt)).total_seconds()
    wait = (
        (datetime.strptime(start_run, fmt) - datetime.strptime(first, fmt)).total_seconds()
        if start_run
        else 0
    )
    stages = []
    for item in items:
        stage = item["stage"] or item["status"]
        if not stages or stages[-1] != stage:
            stages.append(stage)
    print(f"repo{repo_id}: 总 {total:.0f}s，排队 {wait:.0f}s，阶段顺序 {' -> '.join(stages)}")

running = [(row["ts"], row["repository_id"]) for row in rows if row["status"] == "RUNNING"]
by_ts: dict[str, set[str]] = defaultdict(set)
for ts, repo_id in running:
    by_ts[ts].add(repo_id)
overlap = {ts: repos for ts, repos in by_ts.items() if len(repos) > 1}
print("同时处于 RUNNING 的时刻数：", len(overlap))
