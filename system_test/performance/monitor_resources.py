"""稳定性监控：按进程树聚合 API 与 worker 的 CPU/内存，每 5 秒写一行。

Windows 上 uvicorn --workers 会由「父进程 → 管理进程 → N 个 spawn 子进程」三层组成，
子进程的 cmdline 是 `multiprocessing.spawn`，因此必须按 ppid 关系遍历，不能只匹配 cmdline。
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

import psutil

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "data/systest/resources.csv")
DURATION = float(sys.argv[2]) if len(sys.argv) > 2 else 1800.0
INTERVAL = 5.0


def _snapshot() -> tuple[dict[int, psutil.Process], dict[int, int]]:
    procs: dict[int, psutil.Process] = {}
    parents: dict[int, int] = {}
    for proc in psutil.process_iter(["pid", "ppid"]):
        procs[proc.pid] = proc
        parents[proc.pid] = proc.info["ppid"] or 0
    return procs, parents


def _descendants(root: int, parents: dict[int, int]) -> set[int]:
    keep = {root}
    changed = True
    while changed:
        changed = False
        for pid, ppid in parents.items():
            if ppid in keep and pid not in keep:
                keep.add(pid)
                changed = True
    return keep


def _roots(procs: dict[int, psutil.Process], marker: str) -> list[int]:
    roots: list[int] = []
    for pid, proc in procs.items():
        try:
            cmd = " ".join(proc.cmdline())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if marker in cmd:
            roots.append(pid)
    return roots


def _measure(pids: set[int], procs: dict[int, psutil.Process]) -> tuple[int, float, float]:
    cpu = 0.0
    rss = 0.0
    alive = 0
    for pid in pids:
        proc = procs.get(pid)
        if proc is None:
            continue
        try:
            cpu += proc.cpu_percent(None)
            rss += proc.memory_info().rss / 1048576
            alive += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return alive, round(cpu, 2), round(rss, 1)


def main() -> int:
    procs, _ = _snapshot()
    for marker in ("app.main:app", "offline.worker"):
        for pid in _roots(procs, marker):
            try:
                procs[pid].cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

    OUT.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ts", "component", "procs", "cpu_percent", "rss_mb"])
        while time.time() - started < DURATION:
            elapsed = round(time.time() - started, 1)
            procs, parents = _snapshot()
            for name, marker in (("api", "app.main:app"), ("worker", "offline.worker")):
                pids: set[int] = set()
                for root in _roots(procs, marker):
                    pids |= _descendants(root, parents)
                if pids:
                    alive, cpu, rss = _measure(pids, procs)
                    writer.writerow([elapsed, name, alive, cpu, rss])
            handle.flush()
            time.sleep(INTERVAL)
    print(f"done -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
