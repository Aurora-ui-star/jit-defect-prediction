"""把阶段采样 CSV 汇总成「各阶段耗时」表。

用法：python summarize_stages.py data/systest/r2_stages.csv [更多 csv ...]
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime
from pathlib import Path


def summarize(path: Path) -> None:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if not rows:
        print(f"{path.name}: 空文件")
        return

    transitions: list[tuple[str, str, int, int]] = []
    for row in rows:
        stage = row["stage"] or row["status"]
        if not transitions or transitions[-1][0] != stage:
            transitions.append((stage, row["timestamp"], int(row["progress_done"] or 0), int(row["progress_total"] or 0)))

    print(f"\n== {path.name} ==")
    print(f"样本 {len(rows)} 行，{rows[0]['timestamp']} → {rows[-1]['timestamp']}，最终 {rows[-1]['status']} {rows[-1]['progress_done']}/{rows[-1]['progress_total']}")

    total = 0.0
    for previous, current in zip(transitions, transitions[1:]):
        seconds = (datetime.fromisoformat(current[1]) - datetime.fromisoformat(previous[1])).total_seconds()
        total += seconds
        print(f"  {previous[0]:<10} {seconds:7.0f}s   （结束时进度 {previous[2]}/{previous[3]}）")
    last_stage, last_ts, _, _ = transitions[-1]
    tail = (datetime.fromisoformat(rows[-1]["timestamp"]) - datetime.fromisoformat(last_ts)).total_seconds()
    total += tail
    print(f"  {last_stage:<10} {tail:7.0f}s   （到结束）")
    print(f"  合计 {total:.0f}s ≈ {total / 60:.1f} 分钟")


if __name__ == "__main__":
    for argument in sys.argv[1:]:
        summarize(Path(argument))
