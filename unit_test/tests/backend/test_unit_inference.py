# === AI 辅助说明 ===
# 本文件共 18 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：16 条（人工逐条复核：输入/期望与 predict_probabilities 实现一致）
# [手写]：2 条（单行输入、空输入两条最简用例由人工改写）
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_inference_15.md
"""批量推理的纯逻辑单元测试：概率校验与行数一致性。

被测函数不读数据库、不加载真实模型，只依赖传入的 ``model`` 对象，因此用
一个记录调用的假模型即可覆盖；落库部分（``persist_predictions``）属于集成口径。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.offline import inference
from app.offline.inference import predict_and_persist, predict_probabilities


class FakeModel:
    """返回预设概率的假模型：记录调用参数，便于断言透传行为。"""

    def __init__(self, scores: list[float], name: str = "fake-model") -> None:
        self.name = name
        self._scores = scores
        self.calls: list[tuple[list[list[float]], object]] = []

    def predict_proba(self, features, *, history=None):  # type: ignore[no-untyped-def]
        self.calls.append(([list(row) for row in features], history))
        return list(self._scores)


# 来源：[AI生成-人工修改]
def test_predict_probabilities_returns_one_score_per_row() -> None:
    """正常：三行特征返回三个概率，且顺序与输入一致。"""
    # Arrange
    model = FakeModel([0.1, 0.5, 0.9])
    features = [[1.0], [2.0], [3.0]]

    # Act
    result = predict_probabilities(model, features)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == [0.1, 0.5, 0.9]


# 来源：[AI生成-人工修改]
def test_predict_probabilities_forwards_history() -> None:
    """正常：history 参数原样透传给模型，不被丢弃或改写。"""
    # Arrange
    model = FakeModel([0.4])
    history = [[0.1, 0.2]]

    # Act
    predict_probabilities(model, [[1.0]], history=history)  # type: ignore[arg-type]

    # Assert（已复核）
    assert model.calls == [([[1.0]], history)]


# 来源：[手写]
def test_predict_probabilities_accepts_single_row() -> None:
    """单行输入：只有一行特征时，返回一个概率。"""
    model = FakeModel([0.7])
    result = predict_probabilities(model, [[3.0]])  # type: ignore[arg-type]
    assert result == [0.7]


# 来源：[手写]
def test_predict_probabilities_accepts_empty_features() -> None:
    """空输入：没有特征时返回空列表，不抛异常。"""
    model = FakeModel([])
    result = predict_probabilities(model, [])  # type: ignore[arg-type]
    assert result == []


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize("score", [0.0, 1.0])
def test_predict_probabilities_accepts_boundary_scores(score: float) -> None:
    """边界：0 与 1 是合法概率，不能被误判为越界。"""
    # Arrange
    model = FakeModel([score])

    # Act
    result = predict_probabilities(model, [[1.0]])  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == [score]


# 来源：[AI生成-人工修改]
@pytest.mark.parametrize("score", [1.0001, -0.0001, 2.0, -1.0])
def test_predict_probabilities_rejects_out_of_range_scores(score: float) -> None:
    """异常：概率越界必须抛 ValueError，而不是静默截断。"""
    # Arrange
    model = FakeModel([score])

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="输出越界概率"):
        predict_probabilities(model, [[1.0]])  # type: ignore[arg-type]


# 来源：[AI生成-人工修改]
def test_out_of_range_error_mentions_model_name() -> None:
    """异常：报错信息带上模型名，便于定位是哪个模型产物有问题。"""
    # Arrange
    model = FakeModel([1.5], name="xgboost-2-8")

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="xgboost-2-8"):
        predict_probabilities(model, [[1.0]])  # type: ignore[arg-type]


# 来源：[AI生成-人工修改]
def test_predict_and_persist_rejects_row_count_mismatch() -> None:
    """异常：特征行数与提交数不一致时立即报错，不进入落库。"""
    # Arrange
    model = FakeModel([0.5])

    # Act / Assert（已复核）
    with pytest.raises(ValueError, match="不一致"):
        predict_and_persist(
            None,  # type: ignore[arg-type]
            model,  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            [[1.0], [2.0]],
            [1, 2, 3],
        )


class FakePredictionRepo:
    """替身仓储：记录写入内容，不触碰数据库。"""

    def __init__(self, existing: set[int] | None = None) -> None:
        self.existing = existing or set()
        self.upserts: list[object] = []

    def existing_commit_ids(self, model_run_id: int, commit_ids: list[int]) -> set[int]:
        return set(self.existing)

    def upsert(self, prediction: object) -> None:
        self.upserts.append(prediction)


class FakeSession:
    """替身会话：记录 execute / commit 调用。"""

    def __init__(self) -> None:
        self.statements: list[object] = []
        self.commits = 0

    def execute(self, statement: object) -> None:
        self.statements.append(statement)

    def commit(self) -> None:
        self.commits += 1


# 来源：[AI生成-人工修改]
def test_persist_predictions_derives_levels_from_probability(monkeypatch) -> None:
    """正常：不传阈值时按全局 0.5 判定，0.5 本身算有缺陷。"""
    # Arrange
    repo = FakePredictionRepo()
    monkeypatch.setattr(inference, "PredictionRepo", lambda session: repo)
    session = FakeSession()

    # Act
    batch = inference.persist_predictions(session, SimpleNamespace(id=7), [(1, 0.5), (2, 0.49)])

    # Assert（已复核）
    assert [item.risk_level for item in repo.upserts] == ["HIGH", "LOW"]
    assert batch.predicted == 2
    assert batch.model_run_id == 7


# 来源：[AI生成-人工修改]
def test_persist_predictions_uses_given_threshold(monkeypatch) -> None:
    """正常：传入阈值时按该阈值判定，0.6 在 0.7 阈值下判无缺陷。"""
    # Arrange
    repo = FakePredictionRepo()
    monkeypatch.setattr(inference, "PredictionRepo", lambda session: repo)
    session = FakeSession()

    # Act
    inference.persist_predictions(session, SimpleNamespace(id=7), [(1, 0.6)], threshold=0.7)

    # Assert（已复核）
    assert [item.risk_level for item in repo.upserts] == ["LOW"]


# 来源：[AI生成-人工修改]
def test_persist_predictions_counts_created_and_updated(monkeypatch) -> None:
    """正常：已存在的提交计入 updated，新提交计入 created。"""
    # Arrange
    repo = FakePredictionRepo(existing={1})
    monkeypatch.setattr(inference, "PredictionRepo", lambda session: repo)
    session = FakeSession()

    # Act
    batch = inference.persist_predictions(session, SimpleNamespace(id=7), [(1, 0.9), (2, 0.1)])

    # Assert（已复核）
    assert (batch.created, batch.updated) == (1, 1)


# 来源：[AI生成-人工修改]
def test_persist_predictions_deletes_other_models_rows(monkeypatch) -> None:
    """正常：写入后只保留本次模型的结果，删除语句被执行一次。"""
    # Arrange
    repo = FakePredictionRepo()
    monkeypatch.setattr(inference, "PredictionRepo", lambda session: repo)
    session = FakeSession()

    # Act
    inference.persist_predictions(session, SimpleNamespace(id=7), [(1, 0.9)])

    # Assert（已复核）
    assert len(session.statements) == 1
    assert "DELETE" in str(session.statements[0]).upper()


# 来源：[AI生成-人工修改]
def test_persist_predictions_commits_once(monkeypatch) -> None:
    """正常：整批写入后只提交一次事务。"""
    # Arrange
    repo = FakePredictionRepo()
    monkeypatch.setattr(inference, "PredictionRepo", lambda session: repo)
    session = FakeSession()

    # Act
    inference.persist_predictions(session, SimpleNamespace(id=7), [(1, 0.9), (2, 0.2)])

    # Assert（已复核）
    assert session.commits == 1

# 来源：[AI生成-人工修改]
def test_predict_and_persist_zips_scores_with_commit_ids(monkeypatch) -> None:
    """正常：打分结果与提交 id 按顺序配对后交给落库函数。"""
    # Arrange
    model = FakeModel([0.8, 0.2])
    captured: dict[str, object] = {}

    def fake_persist(session, model_run, rows, *, threshold=None):  # type: ignore[no-untyped-def]
        captured["rows"] = rows
        captured["threshold"] = threshold
        return "batch"

    monkeypatch.setattr(inference, "persist_predictions", fake_persist)

    # Act
    result = predict_and_persist(
        None,  # type: ignore[arg-type]
        model,  # type: ignore[arg-type]
        SimpleNamespace(id=3),  # type: ignore[arg-type]
        [[1.0], [2.0]],
        [11, 12],
        threshold=0.7,
    )

    # Assert（已复核）
    assert result == "batch"
    assert captured["rows"] == [(11, 0.8), (12, 0.2)]
    assert captured["threshold"] == 0.7
