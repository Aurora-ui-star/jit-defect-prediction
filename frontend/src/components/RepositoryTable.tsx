import { Button, Table } from "antd";
import type { ColumnsType } from "antd/es/table";

import type { Repository, RepoStatus } from "../api/types";
import { STATUS_COLOR } from "../theme/tokens";
import { formatDateTime } from "../utils/format";
import { REPO_STATUS_LABELS } from "../utils/repositories";

interface RepositoryTableProps {
  items: Repository[];
  /** 点击「查看提交」时回调；仅对已完成的仓库可用 */
  onOpenRiskList: (repositoryId: number) => void;
  /** 触发一次重新分析（同步）；未提供时不展示该操作 */
  onResync?: (repositoryId: number) => void;
}

/** 从仓库地址里取出 `owner/name`，作为主名称显示。 */
function repoSlug(url: string): string {
  const trimmed = url.replace(/\/+$/, "").replace(/\.git$/, "");
  const parts = trimmed.split("/");
  return parts.length >= 2 ? `${parts[parts.length - 2]}/${parts[parts.length - 1]}` : trimmed;
}

/** 状态列：圆点 + 文案，颜色与 Figma 一致。 */
function StatusCell({ status }: { status: RepoStatus }) {
  return (
    <span className="status-dot" style={{ color: STATUS_COLOR[status] }}>
      {REPO_STATUS_LABELS[status]}
    </span>
  );
}

/**
 * 仓库列表（Figma 画框 1）。
 *
 * 列：ID / 仓库（名称+路径双行）/ 默认分支 / 已采集提交 / 高风险提交 /
 * 最近同步 / 分析状态 / 操作。高风险数与最近同步时间由 API-02 提供。
 */
export function RepositoryTable({ items, onOpenRiskList, onResync }: RepositoryTableProps) {
  const columns: ColumnsType<Repository> = [
    {
      title: "ID",
      dataIndex: "id",
      width: 64,
      className: "num-cell",
      render: (id: number) => <span className="muted">#{id}</span>,
    },
    {
      title: "仓库",
      dataIndex: "url",
      // 固定宽度而非让它吸收剩余空间：否则名称列会吃掉大半个表宽，
      // 右侧的时间、状态、操作全被挤到边缘，看起来像"散架"。
      width: 300,
      ellipsis: true,
      render: (url: string) => (
        <div className="cell-stack">
          <span className="cell-stack-main">{repoSlug(url)}</span>
          <span className="cell-stack-sub">{url}</span>
        </div>
      ),
    },
    {
      title: "默认分支",
      dataIndex: "default_branch",
      width: 120,
      render: (branch: string | null) =>
        branch ? <span className="branch-pill">{branch}</span> : <span className="muted">—</span>,
    },
    {
      title: "已采集提交",
      dataIndex: "commits",
      width: 110,
      align: "right",
      className: "num-cell",
      render: (commits: number) => commits,
    },
    {
      title: "高风险提交",
      dataIndex: "high_risk_commits",
      width: 110,
      align: "right",
      className: "num-cell",
      render: (count: number) =>
        count > 0 ? <span className="text-danger">{count}</span> : <span className="muted">0</span>,
    },
    {
      title: "最近同步",
      dataIndex: "last_analyzed_at",
      width: 168,
      className: "time-cell",
      render: (value: string | null) =>
        value ? formatDateTime(value) : <span className="muted">尚未同步</span>,
    },
    {
      title: "分析状态",
      dataIndex: "status",
      width: 110,
      render: (status: RepoStatus) => <StatusCell status={status} />,
    },
    {
      title: "操作",
      key: "actions",
      // 不设 width：让这一列吸收剩余宽度，表格因此铺满容器又不挤压其他列
      align: "right",
      render: (_, repo) => (
        <div className="row-actions">
          <Button
            type="link"
            size="small"
            disabled={repo.status !== "DONE"}
            title={repo.status !== "DONE" ? "解析尚未完成" : undefined}
            onClick={() => onOpenRiskList(repo.id)}
          >
            查看提交
          </Button>
          <Button
            type="link"
            size="small"
            disabled={!onResync}
            onClick={() => onResync?.(repo.id)}
          >
            {/* Figma：失败的行显示「重新连接」，其余显示「同步」 */}
            {repo.status === "FAILED" ? "重新连接" : "同步"}
          </Button>
          <Button type="link" size="small" disabled onClick={() => undefined}>
            移除
          </Button>
        </div>
      ),
    },
  ];

  return (
    <Table<Repository>
      rowKey="id"
      columns={columns}
      dataSource={items}
      pagination={false}
      size="middle"
      scroll={{ x: 1040 }}
    />
  );
}
