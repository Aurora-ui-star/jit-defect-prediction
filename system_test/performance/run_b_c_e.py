"""训练 / 预测 / 阈值重算 三段性能测量（B、C、E）。

严格串行执行，避免相互干扰：
1. repo2(httpie 1500) kamei14 经典 4 模型
2. repo2 kamei14+semantic 经典 4 模型
3. repo2 kamei14 深度 4 模型（epochs=10，控制时长）
4. repo2 预测（取 AUC 最优模型）
5. repo2 阈值重算 0.5 → 0.6
6. repo3(requests 2671) 训练 logistic（为预测/阈值提供模型）
7. repo3 预测
8. repo3 阈值重算 0.5 → 0.6

结果写入 data/systest/bce_results.json，逐条追加。
"""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOKEN = Path(r"E:\软件开发实训\data\systest\token.txt").read_text(encoding="ascii").strip()
BASE = "http://127.0.0.1:8001/api/v1"
OUT = Path(r"E:\软件开发实训\data\systest\bce_results.json")

CLASSIC = ["logistic", "random_forest", "xgboost", "naive_bayes"]
DEEP = ["dnn", "cnn", "lstm", "transformer"]


def call(path: str, method: str = "GET", payload: dict | None = None, timeout: int = 300) -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        BASE + path,
        data=body,
        method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def record(results: list[dict], item: dict) -> None:
    results.append(item)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[bce]", json.dumps(item, ensure_ascii=False), flush=True)


def train(repository_id: int, feature_set: str, models: list[str], label: str, **extra) -> dict:
    started = time.time()
    payload = {"feature_set": feature_set, "models": models, **extra}
    batch = call(f"/repositories/{repository_id}/train", "POST", payload)
    batch_id = batch.get("batch_id") or batch["id"]
    while True:
        detail = call(f"/training-batches/{batch_id}")
        if detail.get("status") in {"DONE", "FAILED"}:
            break
        time.sleep(2)
    elapsed = time.time() - started
    return {
        "stage": "train",
        "label": label,
        "repository_id": repository_id,
        "feature_set": feature_set,
        "models": models,
        "batch_id": batch_id,
        "status": detail.get("status"),
        "elapsed_seconds": round(elapsed, 1),
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "model_metrics": [
            {
                "id": item.get("id"),
                "model_type": item.get("model_type"),
                "auc": item.get("metrics", {}).get("auc") if isinstance(item.get("metrics"), dict) else item.get("auc"),
                "f1": item.get("metrics", {}).get("f1") if isinstance(item.get("metrics"), dict) else item.get("f1"),
            }
            for item in detail.get("models") or []
        ],
    }


def best_model(repository_id: int, feature_set: str | None = None) -> int:
    params = f"?feature_set={feature_set}" if feature_set else ""
    models = call(f"/models{params}")
    candidates = [item for item in models if item.get("repository_id") == repository_id and item.get("auc") is not None]
    if not candidates:
        raise RuntimeError(f"仓库 {repository_id} 没有可用模型")
    return max(candidates, key=lambda item: item["auc"])["id"]


def predict(repository_id: int, model_run_id: int, label: str) -> dict:
    started = time.time()
    result = call("/predictions/run", "POST", {"model_run_id": model_run_id, "repository_id": repository_id})
    elapsed = time.time() - started
    return {
        "stage": "predict",
        "label": label,
        "repository_id": repository_id,
        "model_run_id": model_run_id,
        "status": "DONE",
        "elapsed_seconds": round(elapsed, 1),
        "rows": result.get("predicted") or result.get("created") or result,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
    }


def threshold(repository_id: int, value: float, label: str) -> dict:
    started = time.time()
    result = call(f"/repositories/{repository_id}/threshold", "PUT", {"threshold": value})
    elapsed = time.time() - started
    return {
        "stage": "threshold",
        "label": label,
        "repository_id": repository_id,
        "threshold": value,
        "elapsed_seconds": round(elapsed, 1),
        "regraded": result.get("regraded"),
        "metrics_recomputed": result.get("metrics_recomputed"),
        "finished_at": datetime.now().isoformat(timespec="seconds"),
    }


def main() -> None:
    results: list[dict] = []
    OUT.write_text("[]", encoding="utf-8")

    record(results, train(2, "kamei14", CLASSIC, "repo2-kamei14-classic4"))
    record(results, train(2, "kamei14+semantic", CLASSIC, "repo2-semantic-classic4"))
    record(results, train(2, "kamei14", DEEP, "repo2-kamei14-deep4", epochs=10, learning_rate=0.005, hidden=32))

    model_id = best_model(2)
    record(results, predict(2, model_id, "repo2-predict"))
    record(results, threshold(2, 0.6, "repo2-threshold"))

    record(results, train(3, "kamei14", ["logistic"], "repo3-kamei14-logistic"))
    model_id = best_model(3)
    record(results, predict(3, model_id, "repo3-predict"))
    record(results, threshold(3, 0.6, "repo3-threshold"))

    print("[bce] all done", flush=True)


if __name__ == "__main__":
    main()
