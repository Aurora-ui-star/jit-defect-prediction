import { Alert, Button, Card, Progress, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useState } from "react";

import { asApiError } from "../api/client";
import { fetchCommitDetail } from "../api/commits";
import { ERROR_CODES } from "../api/errors";
import type { CommitDetail } from "../api/types";
import { PageHeading } from "../components/PageHeading";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { ShapChart } from "../components/ShapChart";
import { StateHint } from "../components/StateHint";
import { RISK_COLOR } from "../theme/tokens";
import { FEATURE_META, formatFeatureValue } from "../utils/features";
import { formatAuthor, formatDateTime } from "../utils/format";

interface CommitDetailPageProps {
  commitHash: string;
  onBack: () => void;
}

interface DetailError {
  code: string;
  message: string;
}

/**
 * 提交诊断页。
 *
 * 左侧回答“为什么危险”，右侧回答“有多危险”，底部给出完整的 14 维证据。
 * 风险因素同时展示贡献图和自然语言说明，避免评审员只看到一组抽象数字。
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
  const riskColor = detail ? RISK_COLOR[detail.risk_level] : RISK_COLOR.LOW;
  const probability = detail ? Math.round(detail.risk_probability * 100) : 0;

  /** Kamei 14 维表：特征 / 含义 / 本次取值 */
  const featureColumns: ColumnsType<(typeof FEATURE_META)[number]> = [
    {
      title: "特征",
      dataIndex: "short",
      width: 190,
      render: (short: string, meta) => (
        <span className="feature-name-cell">
          <span className="feature-short">{short}</span>
          <span className="feature-cn">{meta.name}</span>
        </span>
      ),
    },
    { title: "含义", dataIndex: "desc" },
    {
      title: "本次取值",
      key: "value",
      width: 140,
      align: "right",
      className: "num-cell",
      render: (_, meta) => formatFeatureValue(detail?.features?.[meta.key], meta.kind),
    },
  ];

  return (
    <>
      <PageHeading
        eyebrow="提交诊断"
        title="提交详情"
        description="查看单次提交的风险结论、14 维特征证据与归因解释。"
        extra={<Button className="soft-button" onClick={onBack}>返回列表</Button>}
      />

      {loading && <StateHint kind="loading" message="正在加载提交详情…" />}

      {!loading && error && (
        <Alert
          type="error"
          showIcon
          message={
            notFound
              ? `未找到该提交（${error.code}）：${error.message}`
              : `加载失败：${error.message}`
          }
        />
      )}

      {!loading && !error && detail && (
        <div className="page-stack detail-page">
          <section className="detail-hero">
            <div className="detail-hero-main">
              <span className="detail-kicker">COMMIT UNDER REVIEW</span>
              <div className="detail-hash-row">
                <code className="commit-hash detail-commit-hash">{detail.commit_hash}</code>
                <RiskLevelTag level={detail.risk_level} />
              </div>
              <p className="detail-hero-copy">
                该提交被模型判定为
                <strong style={{ color: riskColor }}>{probability}%</strong>
                的缺陷引入概率。建议结合下方风险因素与特征证据确定审查优先级。
              </p>
              {(detail.author ||
                detail.committed_at ||
                detail.files_changed !== undefined) && (
                <div className="detail-meta-row">
                  {detail.author && (
                    <span>
                      <em>作者</em>
                      {formatAuthor(detail.author)}
                    </span>
                  )}
                  {detail.committed_at && (
                    <span>
                      <em>提交时间</em>
                      {formatDateTime(detail.committed_at)}
                    </span>
                  )}
                  {detail.files_changed !== undefined && (
                    <span>
                      <em>改动规模</em>
                      +{detail.lines_added ?? 0} / −{detail.lines_deleted ?? 0} ·{" "}
                      {detail.files_changed} 个文件
                    </span>
                  )}
                </div>
              )}
            </div>

            <div className="detail-score" style={{ color: riskColor }}>
              <span className="detail-score-kicker">DEFECT PROBABILITY</span>
              <strong>
                {probability}
                <span>%</span>
              </strong>
              <RiskLevelTag level={detail.risk_level} />
            </div>
          </section>

          <div className="detail-content-grid">
            <div className="detail-column">
              <Card
                title="风险因素归因"
                className="panel-card"
                extra={<span className="panel-kicker">SHAP</span>}
              >
                <ShapChart factors={detail.top_factors} />

                {detail.top_factors.length > 0 && (
                  <div className="reason-list" aria-label="风险因素自然语言说明">
                    {detail.top_factors.slice(0, 5).map((factor, index) => (
                      <div className="reason-item" key={`${factor.feature}-${index}`}>
                        <span className="reason-index">{String(index + 1).padStart(2, "0")}</span>
                        <div>
                          <strong>{factor.feature}</strong>
                          <p>{factor.description}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card
                title="Kamei 14 维特征明细"
                className="panel-card feature-panel"
                extra={<span className="panel-kicker">MODEL INPUT</span>}
              >
                <Table
                  rowKey="key"
                  columns={featureColumns}
                  dataSource={[...FEATURE_META]}
                  pagination={false}
                  size="small"
                />
              </Card>
            </div>

            <aside className="detail-column detail-column-side">
              <Card
                title="风险结论"
                className="panel-card verdict-card"
                extra={<span className="panel-kicker">VERDICT</span>}
              >
                <div className="verdict-score" style={{ color: riskColor }}>
                  {probability}
                  <span className="verdict-unit">%</span>
                </div>
                <div className="verdict-level">
                  <RiskLevelTag level={detail.risk_level} />
                  <span className="muted">该提交引入缺陷的概率</span>
                </div>
                <Progress
                  percent={probability}
                  strokeColor={riskColor}
                  showInfo={false}
                  size={["100%", 8]}
                />
                <div className="threshold-list">
                  <div>
                    <span className="threshold-dot threshold-dot-high" />
                    <span>高风险</span>
                    <strong>≥ 70%</strong>
                  </div>
                  <div>
                    <span className="threshold-dot threshold-dot-medium" />
                    <span>中风险</span>
                    <strong>30%–70%</strong>
                  </div>
                  <div>
                    <span className="threshold-dot threshold-dot-low" />
                    <span>低风险</span>
                    <strong>&lt; 30%</strong>
                  </div>
                </div>
              </Card>

              <Card title="如何阅读" className="panel-card guidance-card">
                <p>
                  先看风险因素的自然语言说明，再对照 14 维特征确认改动规模、
                  历史上下文与作者经验。风险概率是排序信号，不替代人工审查。
                </p>
              </Card>
            </aside>
          </div>
        </div>
      )}
    </>
  );
}
