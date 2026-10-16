import { useEffect, useState } from "react";

import { asApiError } from "../api/client";
import { fetchCommitDetail } from "../api/commits";
import { ERROR_CODES } from "../api/errors";
import type { CommitDetail } from "../api/types";
import { ContributionBar } from "../components/ContributionBar";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { StateHint } from "../components/StateHint";
import { formatProbability } from "../utils/format";
import { toFeatureRows } from "../utils/features";

interface CommitDetailPageProps {
  commitHash: string;
  onBack: () => void;
}

interface DetailError {
  code: string;
  message: string;
}

/**
 * 提交详情页（任务 8.3）。
 *
 * 展示单次提交的缺陷概率、风险等级、Kamei 14 维特征明细，
 * 以及风险因素贡献图与自然语言说明——后者是本产品相对通用告警的差异点：
 * 不止告诉评审员「这个提交危险」，还要回答「为什么危险」。
 */
export function CommitDetailPage({ commitHash, onBack }: CommitDetailPageProps) {
  const [detail, setDetail] = useState<CommitDetail | null>(null);
  const [error, setError] = useState<DetailError | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchCommitDetail(commitHash)
      .then((result) => {
        if (!cancelled) setDetail(result);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const apiError = asApiError(cause);
        setDetail(null);
        setError({ code: String(apiError.code), message: apiError.message });
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [commitHash]);

  const notFound = error?.code === ERROR_CODES.COMMIT_NOT_FOUND;
  const rows = toFeatureRows(detail?.features);

  return (
    <section className="card">
      <div className="card-head">
        <h2>提交详情</h2>
        <button type="button" onClick={onBack}>
          返回风险列表
        </button>
      </div>

      {loading && <StateHint kind="loading" message="正在加载提交详情…" />}

      {!loading && error && (
        <StateHint
          kind="error"
          message={
            notFound
              ? `未找到该提交（${error.code}）：${error.message}`
              : `加载失败：${error.message}`
          }
        />
      )}

      {!loading && !error && detail && (
        <>
          <dl className="detail-meta">
            <div className="detail-meta-item">
              <dt>提交哈希</dt>
              <dd>
                <code>{detail.commit_hash}</code>
              </dd>
            </div>
            <div className="detail-meta-item">
              <dt>缺陷概率</dt>
              <dd className="num">{formatProbability(detail.risk_probability)}</dd>
            </div>
            <div className="detail-meta-item">
              <dt>风险等级</dt>
              <dd>
                <RiskLevelTag level={detail.risk_level} />
              </dd>
            </div>
          </dl>

          <h3 className="section-title">风险因素与说明</h3>
          <ContributionBar factors={detail.top_factors} />

          <h3 className="section-title">Kamei 14 维特征明细</h3>
          <table className="table feature-table">
            <thead>
              <tr>
                <th className="feature-no">编号</th>
                <th>特征</th>
                <th className="num">取值</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={row.meta.key}>
                  <td className="feature-no">F{index + 1}</td>
                  <td>
                    <span className="feature-short">{row.meta.short}</span>
                    <span className="feature-name">{row.meta.name}</span>
                  </td>
                  <td className="num">{row.text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
