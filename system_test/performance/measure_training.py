"""训练耗时测量：提交训练 → 轮询批次 → 汇总每个模型的指标与总耗时。

用法：
    python measure_training.py <repository_id> <feature_set> <model1,model2,...> [输出json]

示例：
    python measure_training.py 2 kamei14 logistic,random_forest,xgboost,naive_bayes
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
OUT_DIR = Path(r"E:\软件开发实训\data\systest")


def request_json(path: str, method: str = "GET", payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def main() -> None:
    repository_id = int(sys.argv[1])
    feature_set = sys.argv[2]
    models = [item.strip() for item in sys.argv[3].split(",") if item.strip()]
    label = sys.argv[4] if len(sys.argv) > 4 else f"train-{feature_set}-{len(models)}models"
    target = OUT_DIR / f"{label}.json"
    samples_csv = OUT_DIR / f"{label}-samples.csv"

    started = time.time()
    print(f"[train] POST /repositories/{repository_id}/train feature_set={feature_set} models={models}", flush=True)
    batch = request_json(
        f"/repositories/{repository_id}/train",
        method="POST",
        payload={"feature_set": feature_set, "models": models},
    )
    batch_id = batch["id"]
    queued_at = datetime.now().isoformat(timespec="seconds")

    transitions = []
    with samples_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "status", "models_done", "models_total"])
        while True:
            detail = request_json(f"/training-batches/{batch_id}")
            status = detail.get("status")
            model_rows = detail.get("models") or []
            done = sum(1 for item in model_rows if item.get("status") == "DONE")
            writer.writerow([datetime.now().isoformat(timespec="seconds"), status, done, len(model_rows)])
            handle.flush()
            if not transitions or transitions[-1]["status"] != status:
                transitions.append({"status": status, "at": datetime.now().isoformat(timespec="seconds")})
            if status in {"DONE", "FAILED"}:
                break
            time.sleep(2)

    elapsed = time.time() - started
    detail = request_json(f"/training-batches/{batch_id}")
    models_summary = []
    for item in detail.get("models") or []:
        models_summary.append(
            {
                "name": item.get("name"),
                "type": item.get("model_type"),
                "status": item.get("status"),
                "auc": item.get("metrics", {}).get("auc") if isinstance(item.get("metrics"), dict) else item.get("auc"),
                "duration_seconds": item.get("duration_seconds"),
            }
        )

    payload = {
        "label": label,
        "repository_id": repository_id,
        "feature_set": feature_set,
        "models": models,
        "batch_id": batch_id,
        "queued_at": queued_at,
        "status": detail.get("status"),
        "elapsed_seconds": round(elapsed, 1),
        "transitions": transitions,
        "model_rows": models_summary,
        "raw_config": detail.get("config"),
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"label": label, "status": payload["status"], "elapsed_seconds": payload["elapsed_seconds"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
