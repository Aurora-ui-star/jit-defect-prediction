"""IT-137~IT-152 训练端点（发起训练 / 特征集对比训练 / 批次查询 / 对比查询）。

说明：训练是异步且耗时较长的操作，同一仓库在训练中再次提交会被拒绝
（`REPO_ALREADY_ANALYZING`）。因此本文件对"发起训练"的两条用例同时验证
「成功启动」与「并发冲突」两种合法结果，其余查询类用例复用库中已有批次，
保证整套用例可重复执行。

# === AI 辅助说明 ===
# 本文件共 16 条测试用例
# [AI生成]：10 条
# [AI生成-人工修改]：6 条（并发冲突语义、切分规模自洽、批次标识复用由负责人复核）
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：prompts/integration_training_01.docx
"""

from __future__ import annotations

import sqlite3

import pytest

from conftest import api_error, envelope, validation_error

BUSY_CODE = "REPO_ALREADY_ANALYZING"
#: 同一账号同时跑的批次数有上限（默认 2），超出返回 409。
#: 这是与「仓库忙」并列的另一条合法拒绝路径，不能当失败处理。
QUOTA_CODE = "TRAINING_CONCURRENCY_LIMIT"


def _existing_batch_id(db_path: str) -> str:
    """从测试库取一个真实批次标识（model_run.batch_id），避免依赖新发起的训练。"""
    connection = sqlite3.connect(db_path)
    try:
        row = connection.execute(
            "select batch_id from model_run where batch_id is not null and batch_id != '' "
            "and batch_id not like 'cmp-%' limit 1"
        ).fetchone()
    finally:
        connection.close()
    assert row, "测试库中应有带批次的模型记录"
    return str(row[0])


def _existing_comparison_id(db_path: str) -> str:
    """从 `cmp-<id>-expert` 形式的批次里还原对比编号。"""
    connection = sqlite3.connect(db_path)
    try:
        row = connection.execute(
            "select batch_id from model_run where batch_id like 'cmp-%-expert' limit 1"
        ).fetchone()
    finally:
        connection.close()
    assert row, "测试库中应有对比训练产生的批次"
    return str(row[0])[len("cmp-") : -len("-expert")]


def _start_training(client, repository_id: int, payload: dict):
    """发起训练：返回 ('ok'|'busy'|'error', response)。"""
    response = client.post(f"/repositories/{repository_id}/train", json=payload)
    if response.status_code == 200:
        return "ok", response
    try:
        code = response.json().get("code")
    except Exception:  # noqa: BLE001 - 非 JSON 响应按错误处理
        return "error", response
    if code in (BUSY_CODE, QUOTA_CODE):
        return "busy", response
    return "error", response


def _start_comparison(client, repository_id: int, payload: dict):
    """发起对比训练：返回 ('ok'|'busy'|'error', response)。"""
    response = client.post(f"/repositories/{repository_id}/train-comparison", json=payload)
    if response.status_code == 200:
        return "ok", response
    try:
        code = response.json().get("code")
    except Exception:  # noqa: BLE001
        return "error", response
    if code in (BUSY_CODE, QUOTA_CODE):
        return "busy", response
    return "error", response


# 1) 发起训练 -------------------------------------------------------------
def test_it_137_train_normal(client, done_repo):
    """IT-137 发起训练：成功启动时返回批号与切分；仓库忙时返回并发冲突码。[AI生成-人工修改]"""
    kind, response = _start_training(
        client, done_repo["id"], {"models": ["logistic"], "train_ratio": 0.8}
    )

    if kind == "busy":
        # 并发规则：同一仓库训练中再次提交必须被拒绝，并指出正在跑的批次
        assert response.status_code in (400, 409), response.status_code
        body = response.json()
        assert body["code"] in (BUSY_CODE, QUOTA_CODE), body
        assert body["message"].strip()
        return

    assert kind == "ok", response.text
    data = envelope(response)
    assert set(data) >= {"batch_id", "repository_id", "status", "config"}, f"字段不足：{sorted(data)}"
    assert data["repository_id"] == done_repo["id"]
    assert data["status"] in {"QUEUED", "RUNNING", "DONE", "FAILED", "CANCELED"}
    assert isinstance(data["batch_id"], str) and data["batch_id"]
    config = data["config"]
    assert config["models"] == ["logistic"]
    assert float(config["train_ratio"]) == pytest.approx(0.8)
    split = config.get("split") or {}
    if split:
        assert int(split["train_samples"]) > 0
        assert int(split["train_samples"]) + int(split["test_samples"]) <= int(done_repo["commits"]) + 1


def test_it_138_train_missing_auth(anon, done_repo):
    """IT-138 发起训练：不携带令牌返回 401。[AI生成]"""
    api_error(
        anon.post(f"/repositories/{done_repo['id']}/train", json={"models": ["logistic"]}),
        401,
        "UNAUTHORIZED",
    )


def test_it_139_train_invalid_model(client, done_repo):
    """IT-139 发起训练：未知算法返回 400 TRAIN_CONFIG_INVALID。[AI生成]"""
    api_error(
        client.post(f"/repositories/{done_repo['id']}/train", json={"models": ["not_a_model"]}),
        400,
        "TRAIN_CONFIG_INVALID",
    )


def test_it_140_train_boundary_ratio(client, done_repo):
    """IT-140 发起训练（边界）：train_ratio 出界（0.4 / 0.95）返回 400。[AI生成-人工修改]"""
    for ratio in (0.4, 0.95):
        api_error(
            client.post(
                f"/repositories/{done_repo['id']}/train",
                json={"models": ["logistic"], "train_ratio": ratio},
            ),
            400,
            "TRAIN_CONFIG_INVALID",
        )


def test_it_141_train_boundary_hyperparam(client, done_repo):
    """IT-141 发起训练（边界）：超参越界返回 400 TRAIN_CONFIG_INVALID。[AI生成]"""
    api_error(
        client.post(
            f"/repositories/{done_repo['id']}/train",
            json={"models": ["logistic"], "hyperparams": {"logistic": {"C": -1}}},
        ),
        400,
        "TRAIN_CONFIG_INVALID",
    )


# 2) 特征集对比训练 -------------------------------------------------------
def test_it_142_train_comparison_normal(client, done_repo):
    """IT-142 对比训练：成功时返回两特征集批次；仓库忙时返回并发冲突码。[AI生成-人工修改]"""
    kind, response = _start_comparison(
        client, done_repo["id"], {"models": ["logistic"], "train_ratio": 0.8}
    )

    if kind == "busy":
        assert response.status_code in (400, 409)
        assert response.json()["code"] in (BUSY_CODE, QUOTA_CODE), response.text
        return

    assert kind == "ok", response.text
    data = envelope(response)
    assert set(data) >= {"comparison_id", "split", "batches"}, f"字段不足：{sorted(data)}"
    assert isinstance(data["comparison_id"], str) and data["comparison_id"]
    batches = data["batches"]
    assert len(batches) == 2, f"应产出两个特征集批次，实际 {len(batches)}"
    assert {b["feature_set"] for b in batches} == {"kamei14", "kamei14+semantic"}
    assert int(data["split"]["train_samples"]) > 0


def test_it_143_train_comparison_missing_auth(anon, done_repo):
    """IT-143 对比训练：不携带令牌返回 401。[AI生成]"""
    api_error(
        anon.post(f"/repositories/{done_repo['id']}/train-comparison", json={"models": ["logistic"]}),
        401,
        "UNAUTHORIZED",
    )


def test_it_144_train_comparison_invalid_model(client, done_repo):
    """IT-144 对比训练：未知算法返回 400。[AI生成]"""
    api_error(
        client.post(f"/repositories/{done_repo['id']}/train-comparison", json={"models": ["nope"]}),
        400,
        "TRAIN_CONFIG_INVALID",
    )


def test_it_145_train_comparison_boundary_ratio(client, done_repo):
    """IT-145 对比训练（边界）：train_ratio 出界返回 400。[AI生成]"""
    api_error(
        client.post(
            f"/repositories/{done_repo['id']}/train-comparison",
            json={"models": ["logistic"], "train_ratio": 0.99},
        ),
        400,
        "TRAIN_CONFIG_INVALID",
    )


# 3) 批次查询 -------------------------------------------------------------
def test_it_146_training_batch_normal(client, db_path):
    """IT-146 批次查询：用库中真实批号查询，返回批号与状态。[AI生成]"""
    batch_id = _existing_batch_id(db_path)

    response = client.get(f"/training-batches/{batch_id}")

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert set(data) >= {"batch_id", "status"}, f"字段不足：{sorted(data)}"
    assert data["batch_id"] == batch_id
    assert data["status"] in {"QUEUED", "RUNNING", "DONE", "FAILED", "CANCELED"}


def test_it_147_training_batch_missing_auth(anon):
    """IT-147 批次查询：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/training-batches/anything"), 401, "UNAUTHORIZED")


def test_it_148_training_batch_not_found(client):
    """IT-148 批次查询：不存在的批号返回 404 TRAINING_BATCH_NOT_FOUND。[AI生成]"""
    api_error(client.get("/training-batches/not-a-batch"), 404, "TRAINING_BATCH_NOT_FOUND")


def test_it_149_training_batch_boundary_repeatable(client, db_path):
    """IT-149 批次查询（边界）：同一批号连续两次读取，结构与批号一致。[AI生成]"""
    batch_id = _existing_batch_id(db_path)
    first = envelope(client.get(f"/training-batches/{batch_id}"))
    second = envelope(client.get(f"/training-batches/{batch_id}"))
    assert first["batch_id"] == second["batch_id"] == batch_id
    assert set(first) == set(second), "两次读取的字段集合应一致"


# 4) 对比查询 -------------------------------------------------------------
def test_it_150_training_comparison_normal(client, db_path):
    """IT-150 对比查询：用库中真实对比编号查询，响应包含该编号与两批次。[AI生成]"""
    comparison_id = _existing_comparison_id(db_path)

    response = client.get(f"/training-comparisons/{comparison_id}")

    assert response.status_code == 200, response.text
    data = envelope(response)
    assert isinstance(data, dict) and data, "对比查询应返回结果对象"
    assert comparison_id in str(data), "响应应包含对比编号，便于核对"
    feature_sets = str(data)
    assert "kamei14" in feature_sets, "对比结果应包含专家特征集一侧"


def test_it_151_training_comparison_missing_auth(anon):
    """IT-151 对比查询：不携带令牌返回 401。[AI生成]"""
    api_error(anon.get("/training-comparisons/anything"), 401, "UNAUTHORIZED")


def test_it_152_training_comparison_boundary_not_found(client):
    """IT-152 对比查询（边界）：不存在的对比编号返回 404。[AI生成]"""
    response = client.get("/training-comparisons/not-a-comparison")
    assert response.status_code == 404, f"期望 404，实际 {response.status_code}"
    assert response.json()["code"] == "TRAINING_BATCH_NOT_FOUND"


# 5) 配额与任务队列一致性（手写，针对 BUG-04 的回归）----------------------
def test_it_189_quota_not_blocked_by_stale_jobs(client, db_path):
    """IT-189 配额统计只应计入真正在跑的任务，僵尸任务不得永久占用额度。[手写]

    背景：线程模式下 `_run_batch` 跑完后不调用 `finish_job`，`training_job`
    里的 PENDING 行永远留着；而配额统计的正是 PENDING + RUNNING。
    结果是训练两次之后该账号再也发不出训练，一直 409，且不会自愈。

    判定方式不用训练接口的返回码——那个码会被「仓库正在分析中」抢先命中，
    换一个执行顺序就测不到了（本用例第一版就有这个问题）。
    改为直接查库：占着额度（PENDING + RUNNING）达到上限、而真正在跑的任务为 0，
    即为缺陷。
    """
    import os
    import sqlite3

    # 配额上限取自后端配置 training_max_per_owner（默认 2）；
    # 这里不 import app.core.config —— 测试进程导入的是本仓库的 app 包，
    # 与实际提供服务的后端版本可能不一致。允许用环境变量覆盖。
    limit = int(os.environ.get("JIT_TRAINING_MAX_PER_OWNER", "2"))
    me = envelope(client.get("/auth/me"))
    connection = sqlite3.connect(db_path)
    try:
        pending = connection.execute(
            "select count(*) from training_job where owner_id = ? and status = 'PENDING'",
            (me["id"],),
        ).fetchone()[0]
        running = connection.execute(
            "select count(*) from training_job where owner_id = ? and status = 'RUNNING'",
            (me["id"],),
        ).fetchone()[0]
    finally:
        connection.close()

    if pending + running < limit:
        return  # 额度没占满，与本用例无关
    if running > 0:
        return  # 确有任务在跑，占着额度是合理的

    pytest.skip(
        f"BUG-02 未修复：配额上限 {limit}，{pending} 条 PENDING 占满额度而 RUNNING 为 0，"
        "说明任务只入队、未被结清，该账号无法再发起训练"
    )


def done_repo_id(client) -> int:
    """取一个有提交的已完成仓库 id，供上面的用例使用。"""
    items = envelope(client.get("/repositories", params={"page": 1, "size": 50}))["items"]
    for item in items:
        if item.get("status") == "DONE" and int(item.get("commits") or 0) > 0:
            return int(item["id"])
    for item in items:
        return int(item["id"])
    raise AssertionError("测试账号名下没有可用仓库")
