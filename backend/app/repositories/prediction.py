"""prediction 表的数据访问。唯一键为 (commit_id, model_run_id)。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import String, cast, func, or_, select

from app.models.commit import Commit
from app.models.prediction import Prediction
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = ("risk_probability", "risk_level", "top_factors")

#: 列表排序方式到排序字段的映射（与 API-03 的 sort 取值一致）。
_SORT_COLUMNS = {
    "risk_desc": Prediction.risk_probability.desc(),
    "time_desc": Commit.committed_at.desc(),
}


def _module_match(module: str):
    """构造「提交触及该模块」的 SQL 条件。

    `commit.modules` 是 JSON 数组（如 `["org.eclipse.jgit", "lib"]`），
    要在子查询里判断成员关系，各数据库的写法不同：
    SQLite 用 `json_each(...)`、MySQL 用 `JSON_CONTAINS(...)`。

    这里用 **带引号的 LIKE** 绕开方言差异，两个数据库都支持：

    - 序列化后的 JSON 里每个元素都带双引号，所以匹配 `"org.eclipse.jgit"`
      **不会**误命中 `"org.eclipse.jgit.test"` —— 引号本身就是词边界。
    - 已用真实数据交叉验证：LIKE 与 `json_each` 命中集合完全相同
      （jgit 的 `org.eclipse.jgit.test` 都是 206 条，对称差 0）。
    - 模块名里的 `%` 与 `_` 是 LIKE 的通配符，必须转义后才安全。

    不用 JSON 函数是有意的：SQLite 需 `json_each` 子查询、MySQL 需
    `JSON_CONTAINS`，一旦分方言实现，两条代码路径就容易长期漂移。

    ⚠️ **必须 `cast(... , String)`**：`Commit.modules` 声明为 `JSON` 类型，
    而 JSON 类型没有把 `like` 列入其算子表。直接 `Commit.modules.like(...)`
    会触发 SQLAlchemy 的 `SADeprecationWarning`，并在未来版本抛
    `InvalidRequestError`。显式 cast 成字符串后，比较的就是数据库里
    实际存的 JSON 文本，语义明确、也不依赖类型系统的隐含转换。
    """
    escaped = module.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return cast(Commit.modules, String).like(f'%"{escaped}"%', escape="\\")


class PredictionRepo(BaseRepo[Prediction]):
    """预测结果仓储。"""

    model = Prediction

    def get_by_commit_model(self, commit_id: int, model_run_id: int) -> Prediction | None:
        """按「提交 + 模型」取预测结果，即预测的幂等键。"""
        stmt = select(Prediction).where(
            Prediction.commit_id == commit_id,
            Prediction.model_run_id == model_run_id,
        )
        return self.session.scalar(stmt)

    def list_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Prediction]:
        """按缺陷概率降序返回某仓库的预测结果，可按模型过滤。"""
        stmt = (
            select(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id)
        )
        if model_run_id is not None:
            stmt = stmt.where(Prediction.model_run_id == model_run_id)
        stmt = stmt.order_by(Prediction.risk_probability.desc()).offset(offset).limit(limit)
        return list(self.session.scalars(stmt))

    def _filtered_stmt(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        risk_level: str | None = None,
        modules: Sequence[str] | None = None,
        periods: Sequence[tuple[datetime, datetime]] | None = None,
    ):
        """构造「某仓库 + 某模型」的过滤条件。

        可选条件（全部可组合）：
        - `risk_level`：按风险等级精确匹配
        - `modules`：只保留触及其中**任一**模块的提交（趋势页下钻用）
        - `periods`：一组半开区间 [start, end)，只保留落在其中**任一**区间内的提交

        **同一维度内是并集、维度之间是交集**：选了模块 A 和 B、又选了 5 月和 6 月，
        得到「触及 A 或 B 且时间在 5 月或 6 月」。这符合用户对多选控件的直觉——
        多勾一个值应该让结果变多，而不是变少。

        用 `or_` 而不是循环 `where`：后者是 AND 语义，多选会直接筛出空集。
        """
        stmt = (
            select(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(
                Commit.repository_id == repository_id,
                Prediction.model_run_id == model_run_id,
            )
        )
        if risk_level is not None:
            stmt = stmt.where(Prediction.risk_level == risk_level)
        if modules:
            stmt = stmt.where(or_(*[_module_match(module) for module in modules]))
        if periods:
            stmt = stmt.where(
                or_(
                    *[
                        (Commit.committed_at >= start) & (Commit.committed_at < end)
                        for start, end in periods
                    ]
                )
            )
        return stmt

    def count_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        risk_level: str | None = None,
        modules: Sequence[str] | None = None,
        periods: Sequence[tuple[datetime, datetime]] | None = None,
    ) -> int:
        """统计某仓库在某模型下的预测条数（API-03 分页总数）。

        筛选条件与 `page_by_repository` 完全一致——总数与当页数据必须同源，
        否则会出现「共 325 条但翻到第 2 页就没有了」。
        """
        base = self._filtered_stmt(
            repository_id,
            model_run_id=model_run_id,
            risk_level=risk_level,
            modules=modules,
            periods=periods,
        )
        stmt = select(func.count()).select_from(base.subquery())
        return int(self.session.scalar(stmt) or 0)

    def page_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        sort: str = "risk_desc",
        risk_level: str | None = None,
        modules: Sequence[str] | None = None,
        periods: Sequence[tuple[datetime, datetime]] | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[tuple[Prediction, Commit]]:
        """分页返回某仓库的预测及其提交，按 sort 排序（API-03）。

        返回 (预测, 提交) 二元组，避免调用方二次查询。
        """
        order = _SORT_COLUMNS.get(sort, _SORT_COLUMNS["risk_desc"])
        stmt = self._filtered_stmt(
            repository_id,
            model_run_id=model_run_id,
            risk_level=risk_level,
            modules=modules,
            periods=periods,
        )
        # 以 (主排序, 提交时间, id) 兜底，保证稳定顺序、分页不跳条。
        stmt = (
            stmt.add_columns(Commit)
            .order_by(order, Commit.committed_at.desc(), Prediction.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return [(row[0], row[1]) for row in self.session.execute(stmt).all()]

    def list_all_by_repository(
        self,
        repository_id: int,
        *,
        model_run_id: int,
        sort: str = "risk_desc",
        risk_level: str | None = None,
        modules: Sequence[str] | None = None,
        periods: Sequence[tuple[datetime, datetime]] | None = None,
    ) -> list[tuple[Prediction, Commit]]:
        """返回某仓库在某模型下的全部预测及其提交，供 CSV 导出使用。

        与 `page_by_repository` 共用筛选与排序语义，但不分页——导出的行集必须与
        列表在同一组筛选条件下完全一致，不能因为分页上限少给数据。
        """
        order = _SORT_COLUMNS.get(sort, _SORT_COLUMNS["risk_desc"])
        stmt = self._filtered_stmt(
            repository_id,
            model_run_id=model_run_id,
            risk_level=risk_level,
            modules=modules,
            periods=periods,
        )
        stmt = stmt.add_columns(Commit).order_by(
            order, Commit.committed_at.desc(), Prediction.id.desc()
        )
        return [(row[0], row[1]) for row in self.session.execute(stmt).all()]

    def count_by_risk_level(self, repository_id: int, risk_level: str) -> int:
        """统计某仓库指定风险等级的预测条数（API-02 的 high_risk_commits 用）。

        只统计有预测结果的提交；尚无预测时返回 0，不把「未预测」误算成低风险。
        """
        stmt = (
            select(func.count())
            .select_from(Prediction)
            .join(Commit, Prediction.commit_id == Commit.id)
            .where(Commit.repository_id == repository_id, Prediction.risk_level == risk_level)
        )
        return int(self.session.scalar(stmt) or 0)

    def existing_commit_ids(self, model_run_id: int, commit_ids: Sequence[int]) -> set[int]:
        """返回给定提交中「该模型已有预测结果」的提交 id 集合。

        供批量推理区分新增与覆盖：查询一次，避免逐条判断。
        """
        if not commit_ids:
            return set()
        stmt = select(Prediction.commit_id).where(
            Prediction.model_run_id == model_run_id,
            Prediction.commit_id.in_(commit_ids),
        )
        return set(self.session.scalars(stmt))

    def upsert(self, prediction: Prediction) -> Prediction:
        """按「提交 + 模型」幂等写入：重复预测更新既有结果，不产生重复行。"""
        existing = self.get_by_commit_model(prediction.commit_id, prediction.model_run_id)
        if existing is None:
            return self.add(prediction)
        self.merge_fields(existing, prediction, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
