import { Button, Table } from "antd";
import type { ColumnsType } from "antd/es/table";

import type { Repository, RepoStatus } from "../api/types";
import { STATUS_COLOR } from "../theme/tokens";
import { progressViewOf } from "../utils/analysisProgress";
import { formatDateTime } from "../utils/format";
import { REPO_STATUS_LABELS } from "../utils/repositories";

interface RepositoryTableProps {
  items: Repository[];
  /** 点击「查看提交」时回调；仅对已完成的仓库可用 */
  onOpenRiskList: (repositoryId: number) => void;
  /** 触发一次重新分析（同步）；未提供时不展示该操作 */
  onResync?: (repositoryId: number) => void;
  /** 删除仓库及其关联数据；未提供时按钮禁用 */
  onDelete?: (repositoryId: number) => void;
  /**
   * 当前时间戳，用于计算「已等待 / 已运行」时长。
   *
   * 由外部注入而非组件内部取 Date.now()：列表页每 2 秒轮询一次并重渲染，
   * 传入新值即可让时长跟着走；测试里也能固定时间。
   */
  now?: number;
}

/** 从仓库地址里取出 `owner/name`，作为主名称显示。 */
function repoSlug(url: string): string {
  const trimmed = url.replace(/\/+$/, "").replace(/\.git$/, "");
  const parts = trimmed.split("/");
  return parts.length >= 2 ? `${parts[parts.length - 2]}/${parts[parts.length - 1]}` : trimmed;
}

/**
 * 状态列：状态词 + 进度条 + 进度明细。
 *
 * 分工刻意分明：
 * - 状态词来自 `REPO_STATUS_LABELS`（解析中 / 失败 / 排队中 / 已完成），团队约定不变
 * - 进度明细在下方，如「解析提交 42% · 420 / 2000 条」，是 worker 实测进度
 *
 * 数据来自 worker 在解析过程中节流写库（见 utils/analysisProgress.ts）：
 * - 有 `progress_percent` 时显示确定百分比
 * - 只在克隆阶段（总量未知）才退回不确定进度条
 * - 心跳超过 90 秒没更新会提示「可能已停止」，区分「慢」与「死」
 */
function StatusCell({ repo, now }: { repo: Repository; now: number }) {
  const view = progressViewOf(repo, now);

  return (
    <div className="status-cell" style={{ color: STATUS_COLOR[repo.status] }}>
      <span className="status-dot">{REPO_STATUS_LABELS[repo.status]}</span>
      <span
        className={`status-track status-track-${view.shape}`}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        // 不确定形态不报 aria-valuenow：缺省才是"未知进度"的正确语义
        aria-valuenow={view.percent ?? undefined}
        aria-label={`分析进度 ${view.percent === null ? "未知" : `${view.percent}%`}`}
      >
        <span
          className="status-fill"
          style={view.percent === null ? undefined : { width: `${view.percent}%` }}
        />
      </span>
      {view.detail && <span className="status-meta">{view.detail}</span>}
    </div>
  );
}

/**
 * 仓库列表（Figma 画框 1）。
 *
 * 列：ID / 仓库（名称+路径双行）/ 默认分支 / 已采集提交 / 有缺陷提交 /
 * 最近同步 / 分析状态 / 操作。有缺陷数与最近同步时间由 API-02 提供。
 */
export function RepositoryTable({
  items,
  onOpenRiskList,
  onResync,
  onDelete,
  now = Date.now(),
}: RepositoryTableProps) {
  const columns: ColumnsType<Repository> = [
    {
      title: "序号",
      dataIndex: "sequence_no",
      width: 48,
      align: "center",
      className: "num-cell",
      render: (sequenceNo: number | null | undefined) => (
        <span className="muted">
          {sequenceNo === null || sequenceNo === undefined ? "—" : `#${sequenceNo}`}
        </span>
      ),
    },
    {
      title: "仓库",
      dataIndex: "url",
      // 不设 width：配 tableLayout="fixed" 时，本列吸收剩余空间。
      // 它是唯一有双行内容、最长可达 owner/repo + 完整地址的列，
      // 让余量落在这一列最自然，而不是落在操作列上形成一大片空白。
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
      width: 88,
      align: "center",
      className: "repo-col-branch",
      render: (branch: string | null) =>
        branch ? <span className="branch-pill">{branch}</span> : <span className="muted">—</span>,
    },
    {
      title: "已采集提交",
      dataIndex: "commits",
      // 5 个字（约 63px）+ 左右内边距 28px + 与相邻 5 字表头的留白。
      // 124 时两列表头只隔 28px，读起来像一整串「已采集提交 有缺陷提交」
      width: 92,
      align: "center",
      // 不设 align（统一左对齐）：数值右对齐虽是通用规范，但本表数值仅 0–600，
      // 右对齐带来的比较优势有限，却让表头一行出现三种对齐方式——
      // 而 5 字表头右对齐后会紧贴相邻列的表头，读起来像一整串文字。
      className: "num-cell repo-col-commits",
      render: (commits: number) => commits,
    },
    {
      title: "有缺陷提交",
      dataIndex: "high_risk_commits",
      width: 92,
      align: "center",
      className: "num-cell repo-col-high",
      render: (count: number) =>
        count > 0 ? <span className="text-danger">{count}</span> : <span className="muted">0</span>,
    },
    {
      title: "最近同步",
      dataIndex: "last_analyzed_at",
      width: 154,
      align: "center",
      className: "time-cell repo-col-time",
      render: (value: string | null) =>
        value ? formatDateTime(value) : <span className="muted">尚未同步</span>,
    },
    {
      title: "分析状态",
      dataIndex: "status",
      // 加宽：原 100px 放不下「条纹进度条 + 已等待 N 天」两行内容
      width: 160,
      render: (_status: RepoStatus, repo) => <StatusCell repo={repo} now={now} />,
    },
    {
      title: "操作",
      key: "actions",
      // 固定宽度：三个链接文字的总宽 + 间距，保持一行。
      width: 200,
      align: "center",
      fixed: "right",
      // 全部左对齐（含本列）。为避免「同步 / 重新连接」宽度差把后面的
      // 「移除」顶得左右跳，给中间那个链接固定宽度，见 .row-actions-resync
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
            className="row-actions-resync"
            disabled={!onResync}
            onClick={() => onResync?.(repo.id)}
          >
            {/* Figma：失败的行显示「重新连接」，其余显示「同步」 */}
            {repo.status === "FAILED" ? "重新连接" : "同步"}
          </Button>
          <Button
            type="link"
            size="small"
            danger
            disabled={!onDelete}
            onClick={() => onDelete?.(repo.id)}
          >
            移除
          </Button>
        </div>
      ),
    },
  ];

  return (
    <Table<Repository>
      rowKey="id"
      className="repository-table"
      columns={columns}
      dataSource={items}
      pagination={false}
      size="middle"
      // fixed：宽度按声明的列宽分配，弹性列吸收余量。
      // auto 会让浏览器按内容猜宽度，长路径与短文本混在一起时列宽忽宽忽窄。
      tableLayout="fixed"
      scroll={{ x: 1000 }}
    />
  );
}
