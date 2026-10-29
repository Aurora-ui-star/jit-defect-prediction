"""风险清单按模块与时间筛选的测试（任务 7.18 / 7.19）。

重点锁住三件在实现中容易出错的事：

1. **模块名精确匹配** —— `commit.modules` 是 JSON 数组，用带引号的 LIKE 做成员
   判断。必须确认 `org.eclipse.jgit` 不会匹配到 `org.eclipse.jgit.test`
   （前者是后者的字符串前缀，朴素 LIKE 会串）。
2. **总数与当页数据同源** —— 两者若用了不同的筛选条件，会出现
   「共 325 条却翻不到第 2 页」。
3. **「筛出 0 条」不能被当成「还没有预测结果」** —— 后者会返回 409
   让前端提示去跑分析，而实际情况是用户筛得太窄。

另外验证：时间桶边界是左闭右开、跨年正确；导出与列表行集一致。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository, TaskStatus
from app.services.trend import period_bounds

URL = "https://github.com/eclipse-jgit/jgit"


def _model(session: Session) -> ModelRun:
    model = ModelRun(name="random_forest", model_type="random_forest", is_active=True)
    session.add(model)
    session.flush()
    return model


def _commit(
    session: Session,
    repository: Repository,
    *,
    suffix: str,
    modules: list[str],
    committed_at: datetime,
) -> Commit:
    commit = Commit(
        repository_id=repository.id,
        commit_hash=f"{suffix:0<40}"[:40],
        author="dev",
        committed_at=committed_at,
        lines_added=10,
        lines_deleted=2,
        files_changed=1,
        modules=modules,
    )
    session.add(commit)
    session.flush()
    return commit


def _predict(session: Session, commit: Commit, model: ModelRun, level: str, probability: float):
    session.add(
        Prediction(
            commit_id=commit.id,
            model_run_id=model.id,
            risk_probability=probability,
            risk_level=level,
        )
    )


@pytest.fixture()
def seeded(client, session: Session) -> dict:
    """造一个跨模块、跨月份的仓库。

    数据布局（`committed_at` 为 naive UTC，与线上一致）：

    | 提交 | 模块 | 时间 | 等级 |
    | --- | --- | --- | --- |
    | c1 | jgit（也触及 lib） | 2026-05-10 | HIGH |
    | c2 | jgit.test | 2026-05-20 | HIGH |
    | c3 | jgit | 2026-06-05 | LOW |
    | c4 | jgit.test | 2026-06-15 | MEDIUM |
    | c5 | lib | 2026-06-25 | LOW |

    刻意让 c1 **同时触及两个模块**——它必须同时出现在 jgit 与 lib 的结果里。
    """
    model = _model(session)
    repository = Repository(url=URL, status=TaskStatus.DONE.value, max_commits=100)
    session.add(repository)
    session.flush()

    plan = [
        ("c1", ["org.eclipse.jgit", "lib"], datetime(2026, 5, 10), RiskLevel.HIGH, 0.9),
        ("c2", ["org.eclipse.jgit.test"], datetime(2026, 5, 20), RiskLevel.HIGH, 0.85),
        ("c3", ["org.eclipse.jgit"], datetime(2026, 6, 5), RiskLevel.LOW, 0.1),
        ("c4", ["org.eclipse.jgit.test"], datetime(2026, 6, 15), RiskLevel.MEDIUM, 0.5),
        ("c5", ["lib"], datetime(2026, 6, 25), RiskLevel.LOW, 0.2),
    ]
    for suffix, modules, when, level, prob in plan:
        commit = _commit(session, repository, suffix=suffix, modules=modules, committed_at=when)
        _predict(session, commit, model, level.value, prob)
        session.add(
            FeatureVector(
                commit_id=commit.id,
                feature_set=FeatureSet.KAMEI14.value,
                f1_ns=1,
                f2_nd=1,
                f3_nf=1,
                f4_entropy=0.1,
                f5_la=1,
                f6_ld=0,
                f7_lt=1,
                f8_fix=False,
                f9_ndev=1,
                f10_age=1.0,
                f11_sexp=1.0,
                f12_rexp=1.0,
                f13_exp=1.0,
                f14_nuc=1,
            )
        )
    session.commit()
    return {"repository_id": repository.id}


def _total(client, repository_id: int, **params) -> int:
    response = client.get(f"/api/v1/repositories/{repository_id}/predictions", params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]["total"]


# ---------------------------------------------------------------- 模块筛选


def test_filter_by_module(client, seeded) -> None:
    rid = seeded["repository_id"]
    assert _total(client, rid) == 5
    # jgit 被 c1 与 c3 触及
    assert _total(client, rid, module="org.eclipse.jgit") == 2


def test_module_filter_is_exact_not_prefix(client, seeded) -> None:
    """`org.eclipse.jgit` 不得匹配 `org.eclipse.jgit.test`。

    这是本实现最容易出错的地方：JSON 里的 `"org.eclipse.jgit.test"` 以
    `"org.eclipse.jgit` 开头，朴素的 LIKE '%org.eclipse.jgit%' 会把两者串起来。
    加引号后 `"org.eclipse.jgit"` 的闭合引号构成词边界，才不会串。
    """
    rid = seeded["repository_id"]
    jgit = _total(client, rid, module="org.eclipse.jgit")
    jgit_test = _total(client, rid, module="org.eclipse.jgit.test")

    assert jgit == 2, "只应命中 c1、c3"
    assert jgit_test == 2, "只应命中 c2、c4"
    # 两者之和恰好是除去 lib-only 之外的全部，说明没有重叠计数
    assert jgit + jgit_test == 4


def test_commit_touching_multiple_modules_appears_in_each(client, seeded) -> None:
    """c1 同时触及 jgit 与 lib，两个筛选下都应出现。"""
    rid = seeded["repository_id"]
    in_jgit = client.get(
        f"/api/v1/repositories/{rid}/predictions", params={"module": "org.eclipse.jgit"}
    ).json()["data"]["items"]
    in_lib = client.get(f"/api/v1/repositories/{rid}/predictions", params={"module": "lib"}).json()[
        "data"
    ]["items"]

    jgit_hashes = {item["commit_hash"] for item in in_jgit}
    lib_hashes = {item["commit_hash"] for item in in_lib}
    assert jgit_hashes & lib_hashes, "c1 应同时出现在两个模块的结果里"


def test_unknown_module_returns_empty_not_error(client, seeded) -> None:
    """筛出不存在的模块 → 空列表 + total 0，**不能**返回 PREDICTION_NOT_READY。

    若把筛选条件带进「是否就绪」的判断，这里会返回 409，
    前端就会提示「去跑分析」——而实际情况只是筛得太窄。
    """
    rid = seeded["repository_id"]
    response = client.get(
        f"/api/v1/repositories/{rid}/predictions", params={"module": "not.a.real.module"}
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []


# ---------------------------------------------------------------- 时间筛选


def test_filter_by_month(client, seeded) -> None:
    rid = seeded["repository_id"]
    assert _total(client, rid, period="2026-05", granularity="month") == 2
    assert _total(client, rid, period="2026-06", granularity="month") == 3


def test_period_boundary_is_half_open(client, session: Session, seeded) -> None:
    """月度桶是 [当月1日 00:00, 次月1日 00:00)。

    刻意造两条落在边界上的提交：月初那一秒应当被计入，次月月初那一秒不应。
    """
    rid = seeded["repository_id"]
    model = session.query(ModelRun).filter_by(is_active=True).one()
    repository = session.get(Repository, rid)

    on_start = _commit(
        session,
        repository,
        suffix="edge1",
        modules=["edge"],
        committed_at=datetime(2026, 7, 1, 0, 0, 0),
    )
    _predict(session, on_start, model, RiskLevel.LOW.value, 0.1)
    on_next = _commit(
        session,
        repository,
        suffix="edge2",
        modules=["edge"],
        committed_at=datetime(2026, 8, 1, 0, 0, 0),
    )
    _predict(session, on_next, model, RiskLevel.LOW.value, 0.1)
    session.commit()

    assert _total(client, rid, module="edge", period="2026-07", granularity="month") == 1


def test_period_bounds_cross_year() -> None:
    """12 月的桶必须在次年 1 月 1 日结束，不能变成 12 月 31 日或 13 月。"""
    start, end = period_bounds("2025-12", "month")
    assert start == datetime(2025, 12, 1, 0, 0, 0)
    assert end == datetime(2026, 1, 1, 0, 0, 0)


def test_period_bounds_week_uses_iso_monday() -> None:
    start, end = period_bounds("2026-W18", "week")
    assert start.weekday() == 0, "周桶应从 ISO 周一开始"
    assert end - start == timedelta(days=7)


@pytest.mark.parametrize("bad", ["garbage", "2026-13", "2026", "2026-W99"])
def test_invalid_period_returns_400(client, seeded, bad: str) -> None:
    rid = seeded["repository_id"]
    response = client.get(f"/api/v1/repositories/{rid}/predictions", params={"period": bad})
    assert response.status_code == 400
    assert response.json()["code"] == "PERIOD_INVALID"


# ---------------------------------------------------------------- 组合与分页


# ---------------------------------------------------------------- 多值（并集）


def test_multiple_modules_are_union(client, seeded) -> None:
    """多模块必须是并集：多勾一个模块应该看到更多，而不是更少。

    若实现里循环 `where(_module_match(m))`（AND 语义），
    `jgit` + `lib` 会得到「同时触及两者」的 c1 一条，共 1 条；
    并集语义下是 c1、c3（jgit）与 c1、c5（lib），去重后 3 条。
    这两个数差得很明显，所以用它们当判据。
    """
    rid = seeded["repository_id"]
    jgit = _total(client, rid, module="org.eclipse.jgit")
    lib = _total(client, rid, module="lib")
    both = _total(client, rid, module=["org.eclipse.jgit", "lib"])

    assert both >= max(jgit, lib), "并集不应少于任一单值"
    assert both == 3, f"期望 c1/c3/c5 三条并集，实际 {both}"
    # c1 同时触及两个模块，只应出现一次（不是重复计数）
    assert both < jgit + lib, "跨模块提交应去重，总数小于两者相加"


def test_multiple_modules_order_does_not_matter(client, seeded) -> None:
    """取值顺序不同，结果必须相同。"""
    rid = seeded["repository_id"]
    a = _total(client, rid, module=["org.eclipse.jgit", "lib"])
    b = _total(client, rid, module=["lib", "org.eclipse.jgit"])
    assert a == b


def test_repeated_module_is_idempotent(client, seeded) -> None:
    """同一模块传两次，结果与传一次相同。"""
    rid = seeded["repository_id"]
    assert _total(client, rid, module=["lib", "lib"]) == _total(client, rid, module="lib")


def test_multiple_periods_are_union(client, seeded) -> None:
    """多时间桶是并集，且互不重叠的桶总数等于各自相加。"""
    rid = seeded["repository_id"]
    may = _total(client, rid, period="2026-05", granularity="month")
    june = _total(client, rid, period="2026-06", granularity="month")
    both = _total(client, rid, period=["2026-05", "2026-06"], granularity="month")

    # c1/c2 在 5 月，c3/c4/c5 在 6 月
    assert (may, june) == (2, 3)
    assert both == may + june == 5


def test_module_and_period_multi_is_intersection(client, seeded) -> None:
    """两个维度之间是交集：模块并集 ∧ 时间并集。"""
    rid = seeded["repository_id"]
    # jgit 在 5 月：c1；jgit 在 6 月：c3。lib 在 6 月：c5
    got = _total(
        client,
        rid,
        module=["org.eclipse.jgit", "lib"],
        period=["2026-06"],
        granularity="month",
    )
    assert got == 2, "6 月里触及 jgit 或 lib 的是 c3 与 c5"


def test_invalid_period_among_valid_ones_returns_400(client, seeded) -> None:
    """多值里有一个非法就整体 400，不能让其余值「默默生效」。

    否则用户会看到一个数量对不上的列表，却不知道是哪个桶被丢掉了。
    """
    rid = seeded["repository_id"]
    response = client.get(
        f"/api/v1/repositories/{rid}/predictions",
        params=[("period", "2026-05"), ("period", "garbage")],
    )
    assert response.status_code == 400
    assert response.json()["code"] == "PERIOD_INVALID"


def test_export_matches_list_with_multiple_modules(client, seeded) -> None:
    """多值筛选下，导出与列表仍必须一致。"""
    rid = seeded["repository_id"]
    params = [("module", "org.eclipse.jgit"), ("module", "lib")]
    total = _total(client, rid, module=["org.eclipse.jgit", "lib"])
    response = client.get(f"/api/v1/repositories/{rid}/predictions/export", params=params)
    assert response.status_code == 200
    rows = len(response.text.strip().splitlines()) - 1  # 减表头
    assert rows == total


def test_combined_filters(client, seeded) -> None:
    rid = seeded["repository_id"]
    # 2026-05 有 c1(jgit)、c2(jgit.test)；其中只有 jgit 的 c1
    assert _total(client, rid, module="org.eclipse.jgit", period="2026-05") == 1
    # 再加上高风险：c1 是 HIGH，仍为 1
    assert _total(client, rid, module="org.eclipse.jgit", period="2026-05", risk_level="HIGH") == 1
    # 2026-06 的 jgit 是 c3(LOW)，与 HIGH 组合应为 0
    assert _total(client, rid, module="org.eclipse.jgit", period="2026-06", risk_level="HIGH") == 0


def test_total_matches_items_across_pages(client, seeded) -> None:
    """总数与当页数据必须用同一组筛选——否则会「共 2 条却翻不到第 2 页」。"""
    rid = seeded["repository_id"]
    first = client.get(
        f"/api/v1/repositories/{rid}/predictions",
        params={"module": "org.eclipse.jgit", "page": 1, "size": 1},
    ).json()["data"]
    second = client.get(
        f"/api/v1/repositories/{rid}/predictions",
        params={"module": "org.eclipse.jgit", "page": 2, "size": 1},
    ).json()["data"]

    assert first["total"] == 2
    assert second["total"] == 2
    assert len(first["items"]) == 1
    assert len(second["items"]) == 1
    assert first["items"][0]["commit_hash"] != second["items"][0]["commit_hash"]


# ---------------------------------------------------------------- 导出（7.19）


def _csv_rows(response) -> int:
    text = response.text
    lines = [line for line in text.splitlines() if line.strip()]
    return max(len(lines) - 1, 0)


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"module": "org.eclipse.jgit"},
        {"module": "org.eclipse.jgit.test"},
        {"period": "2026-05", "granularity": "month"},
        {"module": "org.eclipse.jgit", "period": "2026-05"},
        {"module": "org.eclipse.jgit", "risk_level": "HIGH"},
    ],
)
def test_export_matches_list_row_count(client, seeded, params: dict) -> None:
    """接口对用户的承诺是「导出 = 屏幕所见」。

    下钻到某模块后若导出仍给全仓数据，用户会以为这 N 条都属于该模块，
    拿去做评审分配就出错了。
    """
    rid = seeded["repository_id"]
    list_total = _total(client, rid, **params)
    export = client.get(f"/api/v1/repositories/{rid}/predictions/export", params=params)

    assert export.status_code == 200
    assert _csv_rows(export) == list_total
    assert export.headers["X-Risk-Count"] == str(list_total)


def test_export_empty_result_keeps_header(client, seeded) -> None:
    rid = seeded["repository_id"]
    export = client.get(
        f"/api/v1/repositories/{rid}/predictions/export",
        params={"module": "not.a.real.module"},
    )
    assert export.status_code == 200
    assert export.headers["X-Risk-Count"] == "0"
    assert _csv_rows(export) == 0
    # 表头仍在，方便用户直接打开确认「确实是空的」而不是文件损坏
    assert export.text.strip().splitlines()[0]
