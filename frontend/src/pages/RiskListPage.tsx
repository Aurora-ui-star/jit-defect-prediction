import { Button, Card, Select, Space, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import { DEFAULT_PAGE_SIZE, fetchRiskPredictions } from "../api/predictions";
import type { RiskPredictionItem, RiskPredictionPage, RiskSort } from "../api/types";
import { PageHeading } from "../components/PageHeading";
import { Pagination } from "../components/Pagination";
import { ProbabilityBar } from "../components/ProbabilityBar";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { StateHint } from "../components/StateHint";
import { formatAuthor, formatDateTime } from "../utils/format";
import { parseRiskLevel } from "../utils/risk";
import type { RiskLevel } from "../utils/risk";
import {
  DEFAULT_RISK_SORT,
  EMPTY_MESSAGES,
  RISK_LEVEL_OPTIONS,
  RISK_SORT_OPTIONS,
  emptyKindOf,
} from "../utils/riskList";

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

  const columns: ColumnsType<RiskPredictionItem> = [
    {
      title: "提交哈希",
      dataIndex: "commit_hash",
      width: 130,
      render: (hash: string) => <code className="commit-hash">{hash.slice(0, 7)}</code>,
    },
    {
      title: "作者",
      dataIndex: "author",
      width: 140,
      render: (author: string | null) => formatAuthor(author),
    },
    {
      title: "提交时间",
      dataIndex: "committed_at",
      width: 170,
      className: "time-cell",
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "缺陷概率",
      dataIndex: "risk_probability",
      width: 190,
      render: (value: number, record) => (
        <ProbabilityBar value={value} level={record.risk_level} />
      ),
    },
    {
      title: "风险等级",
      dataIndex: "risk_level",
      width: 110,
      render: (level_: RiskLevel) => <RiskLevelTag level={level_} />,
    },
  ];

  return (
    <>
      <PageHeading
        title="风险提交"
        description={`仓库 #${repositoryId} 的提交按缺陷引入概率排序，供评审员优先复核高风险改动`}
        extra={data ? `当前生效模型 #${data.model_run_id}` : undefined}
      />

      <div className="risk-layout">
        {/* 左侧筛选卡（Figma 画框 2 左栏） */}
        <Card title="筛选条件" className="risk-filter-card" size="small">
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <div className="filter-block">
              <span className="filter-label">排序</span>
              <Select
                value={sort}
                onChange={(value) => changeSort(value)}
                style={{ width: "100%" }}
                options={RISK_SORT_OPTIONS.map((option) => ({
                  value: option.value,
                  label: option.label,
                }))}
              />
            </div>

            <div className="filter-block">
              <span className="filter-label">风险等级</span>
              <Select
                value={level ?? ""}
                onChange={(value) => changeLevel(parseRiskLevel(value))}
                style={{ width: "100%" }}
                options={RISK_LEVEL_OPTIONS.map((option) => ({
                  value: option.value ?? "",
                  label: option.label,
                }))}
              />
            </div>

            <Button
              block
              onClick={() => {
                changeLevel(null);
                changeSort(DEFAULT_RISK_SORT);
              }}
            >
              重置
            </Button>

            <p className="form-hint">
              风险等级按缺陷概率划分：≥70% 为高风险，30%–70% 为中风险，&lt;30% 为低风险。
            </p>
          </Space>
        </Card>

        {/* 右侧结果卡（Figma 画框 2 右栏） */}
        <Card
          title="提交列表"
          className="risk-result-card"
          extra={
            data ? <span className="muted">共 {data.total} 条</span> : undefined
          }
        >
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
                  <Button type="primary" onClick={() => setPage(1)}>
                    返回第一页
                  </Button>
                ) : undefined
              }
            />
          )}

          {!loading && !error && data && emptyKind === "none" && (
            <>
              <Table<RiskPredictionItem>
                rowKey="commit_hash"
                dataSource={data.items}
                columns={columns}
                pagination={false}
                size="middle"
                scroll={{ x: 720 }}
                onRow={(record) => ({
                  className: onSelectCommit ? "row-clickable" : undefined,
                  onClick: () => onSelectCommit?.(record.commit_hash),
                })}
              />
              <Pagination
                page={page}
                size={DEFAULT_PAGE_SIZE}
                total={data.total}
                onChange={setPage}
              />
            </>
          )}
        </Card>
      </div>
    </>
  );
}
