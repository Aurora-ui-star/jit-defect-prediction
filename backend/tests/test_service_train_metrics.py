from app.services.train_metrics import build_train_metrics


def test_build_train_metrics_returns_all_metrics() -> None:
    metrics = build_train_metrics(
        [1, 0, 1, 0],
        [0.9, 0.4, 0.8, 0.1],
        [3.0, 1.0, 2.0, 1.0],
        threshold=0.5,
    )

    assert metrics["samples"] == 4
    assert metrics["threshold"] == 0.5
    assert metrics["auc"] == 1.0
    assert metrics["f1"] == 1.0
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["mcc"] == 1.0
    assert metrics["recall_at_20pct_loc"] == 0.5
    assert 0.0 <= metrics["popt"] <= 1.0


def test_build_train_metrics_respects_threshold() -> None:
    metrics = build_train_metrics(
        [1, 0, 1, 0],
        [0.9, 0.4, 0.8, 0.1],
        [3.0, 1.0, 2.0, 1.0],
        threshold=0.95,
    )

    assert metrics["auc"] == 1.0
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    assert metrics["f1"] == 0.0
    assert metrics["threshold"] == 0.95
