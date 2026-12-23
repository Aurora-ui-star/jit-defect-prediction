"""补全 B/C/E 剩余步骤：模型评估、预测、阈值重算。"""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOKEN = Path(r"E:\软件开发实训\data\systest\token.txt").read_text(encoding="ascii").strip()
BASE = "http://127.0.0.1:8001/api/v1"
OUT = Path(r"E:\软件开发实训\data\systest\bce_results.json")


def call(path: str, method: str = "GET", payload: dict | None = None, timeout: int = 900) -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        BASE + path,
        data=body,
        method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def save(results: list[dict]) -> None:
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


def models_of(batch_id: str) -> list[dict]:
    items = call("/models")["items"]
    return [item for item in items if item.get("batch_id") == batch_id]


def evaluate(model_id: int) -> dict:
    started = time.time()
    data = call(f"/models/{model_id}/evaluate", "POST")
    return {"elapsed_seconds": round(time.time() - started, 2), **(data.get("metrics") or {})}


def fill_metrics(results: list[dict]) -> None:
    for item in results:
        if item.get("stage") != "train":
            continue
        metrics = []
        for model in models_of(item["batch_id"]):
            evaluated = evaluate(model["id"])
            metrics.append(
                {
                    "id": model["id"],
                    "model_type": model["model_type"],
                    "auc": evaluated.get("auc"),
                    "f1": evaluated.get("f1"),
                    "evaluate_seconds": evaluated["elapsed_seconds"],
                }
            )
        item["model_metrics"] = metrics
        print("[bce] metrics", item["label"], metrics, flush=True)
        save(results)


def best(repository_id: int) -> int:
    items = [item for item in call("/models")["items"] if item.get("repository_id") == repository_id]
    scored = [item for item in items if item.get("auc") is not None] or items
    return max(scored, key=lambda item: (item.get("auc") or 0, item["id"]))["id"]


def predict(repository_id: int, model_run_id: int, label: str) -> dict:
    started = time.time()
    result = call("/predictions/run", "POST", {"model_run_id": model_run_id, "repository_id": repository_id})
    return {
        "stage": "predict",
        "label": label,
        "repository_id": repository_id,
        "model_run_id": model_run_id,
        "elapsed_seconds": round(time.time() - started, 1),
        "rows": result.get("predicted") or result.get("created"),
        "finished_at": datetime.now().isoformat(timespec="seconds"),
    }


def threshold(repository_id: int, value: float, label: str) -> dict:
    started = time.time()
    result = call(f"/repositories/{repository_id}/threshold", "PUT", {"threshold": value})
    return {
        "stage": "threshold",
        "label": label,
        "repository_id": repository_id,
        "threshold": value,
        "elapsed_seconds": round(time.time() - started, 1),
        "regraded": result.get("regraded"),
        "metrics_recomputed": result.get("metrics_recomputed"),
        "finished_at": datetime.now().isoformat(timespec="seconds"),
    }


def train(repository_id: int, feature_set: str, models: list[str], label: str) -> dict:
    started = time.time()
    batch = call(f"/repositories/{repository_id}/train", "POST", {"feature_set": feature_set, "models": models})
    batch_id = batch["batch_id"]
    while True:
        detail = call(f"/training-batches/{batch_id}")
        if detail.get("status") in {"DONE", "FAILED"}:
            break
        time.sleep(2)
    item = {
        "stage": "train",
        "label": label,
        "repository_id": repository_id,
        "feature_set": feature_set,
        "models": models,
        "batch_id": batch_id,
        "status": detail.get("status"),
        "elapsed_seconds": round(time.time() - started, 1),
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "model_metrics": [],
    }
    print("[bce]", item, flush=True)
    return item


def main() -> None:
    results = json.loads(OUT.read_text(encoding="utf-8"))
    fill_metrics(results)

    results.append(predict(2, best(2), "repo2-predict"))
    save(results)
    print("[bce] repo2 predict done", flush=True)

    results.append(threshold(2, 0.6, "repo2-threshold-0.6"))
    save(results)
    results.append(threshold(2, 0.5, "repo2-threshold-restore"))
    save(results)

    results.append(train(3, "kamei14", ["logistic"], "repo3-kamei14-logistic"))
    save(results)
    fill_metrics(results)

    results.append(predict(3, best(3), "repo3-predict"))
    save(results)
    results.append(threshold(3, 0.6, "repo3-threshold-0.6"))
    save(results)
    results.append(threshold(3, 0.5, "repo3-threshold-restore"))
    save(results)
    print("[bce] all done", flush=True)


if __name__ == "__main__":
    main()
