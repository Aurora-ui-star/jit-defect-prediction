# -*- coding: utf-8 -*-
"""把 Kamei 2013 原始 jit.zip 合并成本系统可导入的 CSV。

原始文件位于 ``input/{project}.csv``，每行是 ``transactionid + commitdate +
14 维特征 + bug``。原始 transactionid 只在项目内唯一，因此输出时拼成
``<project>-<transactionid>``，作为数据集内部的稳定样本标识。

用法：
    python scripts/prepare_kamei_dataset.py \
        --zip D:/Downloads/jit.zip \
        --out datasets/kamei2013_jit.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import zipfile
from datetime import datetime
from pathlib import Path

PROJECTS = ("bugzilla", "columba", "jdt", "mozilla", "platform", "postgres")
FEATURE_COLUMNS = (
    "ns",
    "nm",
    "nf",
    "entropy",
    "la",
    "ld",
    "lt",
    "fix",
    "ndev",
    "pd",
    "npt",
    "exp",
    "rexp",
    "sexp",
)


def _iso_datetime(raw: str) -> str:
    value = (raw or "").strip()
    for fmt in ("%Y/%m/%d %H:%M", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).isoformat()
        except ValueError:
            continue
    return value


def prepare(zip_path: Path, out_path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive, out_path.open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["commit_hash", "is_buggy", "project", "committed_at", *FEATURE_COLUMNS]
        )
        for project in PROJECTS:
            member = f"input/{project}.csv"
            with archive.open(member) as source:
                reader = csv.DictReader(
                    io.TextIOWrapper(source, encoding="utf-8-sig", errors="replace")
                )
                count = 0
                for row in reader:
                    transaction = (row.get("transactionid") or "").strip()
                    label = (row.get("bug") or "").strip()
                    if not transaction or label not in ("0", "1"):
                        continue
                    writer.writerow(
                        [
                            f"{project}-{transaction}",
                            label,
                            project,
                            _iso_datetime(row.get("commitdate") or ""),
                            *[(row.get(column) or "").strip() for column in FEATURE_COLUMNS],
                        ]
                    )
                    count += 1
            counts[project] = count
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="合并 Kamei 2013 JIT 数据集")
    parser.add_argument("--zip", type=Path, default=Path("D:/Downloads/jit.zip"))
    parser.add_argument("--out", type=Path, default=Path("datasets/kamei2013_jit.csv"))
    args = parser.parse_args()

    if not args.zip.exists():
        print(f"找不到原始数据：{args.zip}")
        return 1
    counts = prepare(args.zip, args.out)
    for project, count in counts.items():
        print(f"{project}: {count}")
    print(f"合计 {sum(counts.values())} 条 → {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
