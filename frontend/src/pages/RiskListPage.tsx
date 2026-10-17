import { useEffect, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import { DEFAULT_PAGE_SIZE, fetchRiskPredictions } from "../api/predictions";
import type { RiskPredictionPage, RiskSort } from "../api/types";
import { Pagination } from "../components/Pagination";
import { RiskFilterBar } from "../components/RiskFilterBar";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { StateHint } from "../components/StateHint";
import { formatAuthor, formatDateTime, formatProbability } from "../utils/format";
import type { RiskLevel } from "../utils/risk";
import { DEFAULT_RISK_SORT, EMPTY_MESSAGES, emptyKindOf } from "../utils/riskList";

interface RiskListPageProps {
  repositoryId: number;
  /** 点击某条提交时回调；未提供时列表保持只读。 */
  onSelectCommit?: (commitHash: string) => void;
}

interface ListError {
  code: string;
  message: string;
}

/**
 * 风险提交列表页（任务 8.2）。
 *
 * 默认按缺陷概率降序展示，支持按风险等级筛选、按概率或时间排序、分页，
 * 并区分「尚无预测结果」「筛选为空」「分页越界」三种空状态。
 *
 * 切换仓库时请由父组件用 `key={repositoryId}` 重新挂载本组件——这样筛选与页码
 * 会随之重置，且不会先带着上一个仓库的条件多发一次请求。
 */
export function RiskListPage({ repositoryId, onSelectCommit }: RiskListPageProps) {
  const [level, setLevel] = useState<RiskLevel | null>(null);
  const [sort, setSort] = useState<RiskSort>(DEFAULT_RISK_SORT);
  const [page, setPage] = useState(1);

  const [data, setData] = useState<RiskPredictionPage | null>(null);
  const [error, setError] = useState<ListError | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchRiskPredictions(repositoryId, {
      sort,
      risk_level: level ?? undefined,
      page,
      size: DEFAULT_PAGE_SIZE,
    })
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const apiError = asApiError(cause);
        setData(null);
        setError({ code: String(apiError.code), message: apiError.message });
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [repositoryId, sort, level, page]);

  // 改筛选或排序后回到第一页，避免停在一个不再存在的页码上
  const changeLevel = (next: RiskLevel | null) => {
    setLevel(next);
    setPage(1);
  };
  const changeSort = (next: RiskSort) => {
    setSort(next);
    setPage(1);
  };

  const notReady = error?.code === ERROR_CODES.PREDICTION_NOT_READY;
  const emptyKind = data
    ? emptyKindOf({ total: data.total, itemCount: data.items.length, filterLevel: level })
    : "none";

  return (
    <section className="card">
      <div className="card-head">
        <h2>风险提交列表</h2>
        {data && (
          <span className="muted">
            当前生效模型 #{data.model_run_id} · 共 {data.total} 条
          </span>
        )}
      </div>

      <RiskFilterBar
        level={level}
        sort={sort}
        disabled={loading}
        onChangeLevel={changeLevel}
        onChangeSort={changeSort}
      />

      {loading && <StateHint kind="loading" message="正在加载风险提交…" />}

      {!loading && error && (
        <StateHint
          kind="error"
          message={
            notReady
              ? `${error.message}（${error.code}）该仓库的离线分析尚未完成，完成后即可查看风险提交。`
              : `加载失败：${error.message}`
          }
        />
      )}

      {!loading && !error && data && emptyKind !== "none" && (
        <StateHint
          kind="empty"
          message={EMPTY_MESSAGES[emptyKind]}
          action={
            emptyKind === "page-out-of-range" ? (
              <button type="button" onClick={() => setPage(1)}>
                返回第一页
              </button>
            ) : undefined
          }
        />
      )}

      {!loading && !error && data && emptyKind === "none" && (
        <>
          <table className="table">
            <thead>
              <tr>
                <th>提交哈希</th>
                <th>作者</th>
                <th>提交时间</th>
                <th className="num">缺陷概率</th>
                <th>风险等级</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr
                  key={item.commit_hash}
                  className={onSelectCommit ? "row-clickable" : undefined}
                  onClick={() => onSelectCommit?.(item.commit_hash)}
                >
                  <td>
                    {onSelectCommit ? (
                      <button
                        type="button"
                        className="link"
                        onClick={(event) => {
                          // 行本身也响应点击，这里阻止冒泡避免触发两次
                          event.stopPropagation();
                          onSelectCommit(item.commit_hash);
                        }}
                      >
                        <code>{item.commit_hash}</code>
                      </button>
                    ) : (
                      <code>{item.commit_hash}</code>
                    )}
                  </td>
                  <td>{formatAuthor(item.author)}</td>
                  <td className="time-cell">{formatDateTime(item.committed_at)}</td>
                  <td className="num">{formatProbability(item.risk_probability)}</td>
                  <td>
                    <RiskLevelTag level={item.risk_level} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <Pagination
            page={page}
            size={DEFAULT_PAGE_SIZE}
            total={data.total}
            onChange={setPage}
          />
        </>
      )}
    </section>
  );
}
