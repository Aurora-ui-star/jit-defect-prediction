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

  /** Kamei 14 维表：特征 / 含义 / 本次取值（与 Figma 画框 3 一致） */
  const featureColumns: ColumnsType<(typeof FEATURE_META)[number]> = [
    {
      title: "特征",
      dataIndex: "short",
      // 要容下「短名(78px) + 中文名」，110px 会把中文名挤到下一行
      width: 190,
      render: (short: string, meta) => (
        <span>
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
        title="提交详情"
        description="单次提交的缺陷风险判断依据：14 维特征与归因说明"
        extra={
          <Button onClick={onBack}>返回列表</Button>
        }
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
        <div className="page-stack">
          <Card title="提交信息" size="small">
            {/* 不用 Descriptions 的等分列：哈希很长，等分会把概率与等级推到很远处 */}
            <div className="commit-meta">
              <div className="commit-meta-item">
                <span className="commit-meta-label">提交哈希</span>
                <code className="commit-hash">{detail.commit_hash}</code>
              </div>
              <div className="commit-meta-item">
                <span className="commit-meta-label">缺陷概率</span>
                <span
                  className="commit-meta-value"
                  style={{ color: RISK_COLOR[detail.risk_level] }}
                >
                  {/* 与下方「风险结论」的大号数字保持同一精度：
                      原先这里用 formatProbability 保留一位小数（67.5%），
                      下方取整（68%），同一页出现两个数值很容易被当成数据不一致 */}
                  {Math.round(detail.risk_probability * 100)}%
                </span>
              </div>
                <div className="commit-meta-item">
                  <span className="commit-meta-label">风险等级</span>
                  <RiskLevelTag level={detail.risk_level} />
                </div>
                <div className="commit-meta-item">
                  <span className="commit-meta-label">作者</span>
                  <span className="commit-meta-value">{formatAuthor(detail.author)}</span>
                </div>
                <div className="commit-meta-item">
                  <span className="commit-meta-label">提交时间</span>
                  <span className="commit-meta-value">{formatDateTime(detail.committed_at)}</span>
                </div>
                <div className="commit-meta-item">
                  <span className="commit-meta-label">改动规模</span>
                  <span className="commit-meta-value">
                    +{detail.lines_added ?? 0} / -{detail.lines_deleted ?? 0}，{detail.files_changed ?? 0}{" "}
                    个文件
                  </span>
                </div>
            </div>
          </Card>

          <Card title="风险结论" size="small">
            <div className="verdict">
              <div className="verdict-score" style={{ color: RISK_COLOR[detail.risk_level] }}>
                {(detail.risk_probability * 100).toFixed(0)}
                <span className="verdict-unit">%</span>
              </div>
              <div className="verdict-body">
                <div className="verdict-level">
                  <RiskLevelTag level={detail.risk_level} />
                  <span className="muted">该提交引入缺陷的概率</span>
                </div>
                <Progress
                  percent={Math.round(detail.risk_probability * 100)}
                  strokeColor={RISK_COLOR[detail.risk_level]}
                  showInfo={false}
                  size={["100%", 10]}
                />
                <p className="form-hint">
                  判定阈值：≥70% 为高风险，30%–70% 为中风险，&lt;30% 为低风险。
                </p>
              </div>
            </div>
          </Card>

          <Card title="风险因素归因（SHAP）" size="small">
            <ShapChart factors={detail.top_factors} />
          </Card>

          <Card title="Kamei 14 维特征明细" size="small">
            <Table
              rowKey="key"
              columns={featureColumns}
              dataSource={[...FEATURE_META]}
              pagination={false}
              size="small"
            />
          </Card>
        </div>
      )}
    </>
  );
}
