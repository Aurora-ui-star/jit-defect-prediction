import { Button, Table } from "antd";
import type { ColumnsType } from "antd/es/table";

import type { Repository, RepoStatus } from "../api/types";
import { STATUS_COLOR } from "../theme/tokens";
import { elapsedLabel, progressKindOf } from "../utils/analysisProgress";
import { formatDateTime } from "../utils/format";
import { REPO_STATUS_LABELS } from "../utils/repositories";

interface RepositoryTableProps {
  items: Repository[];
  /** 点击「查看提交」时回调；仅对已完成的仓库可用 */
  onOpenRiskList: (repositoryId: number) => void;
  /** 触发一次重新分析（同步）；未提供时不展示该操作 */
  onResync?: (repositoryId: number) => void;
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
 * 状态列：圆点 + 文案 + 细进度条 + 已用时。
 *
 * 进度条**不表示百分比**（后端没有 done/total，见 utils/analysisProgress.ts 的说明），
 * 而是用形态区分四种处境：
 * - QUEUED      静止空条 —— 还没开始
 * - RUNNING     条纹流动 —— 在跑，但不知道还剩多少
 * - DONE        实心满条 —— 完成
 * - FAILED      红色短条 —— 中断
 *
 * 下方的时长是真数据（由 created_at 推算），对排查"是否卡住"最有用：
 * 排队 7 天一眼就知道没有 worker 在消费队列。
 */
function StatusCell({
  status,
  createdAt,
  now,
  commits,
}: {
  status: RepoStatus;
  createdAt: string;
  now: number;
  commits: number;
}) {
  const kind = progressKindOf(status);
  const elapsed = elapsedLabel(status, createdAt, now);

  return (
    <div className="status-cell" style={{ color: STATUS_COLOR[status] }}>
      <span className="status-dot">{REPO_STATUS_LABELS[status]}</span>
      <span className={`status-track status-track-${kind}`} aria-hidden="true">
        <span className="status-fill" />
      </span>
      {elapsed && <span className="status-meta">{elapsed}</span>}
      {/* 已解析的提交数是解析过程中的真实产出，比百分比更能说明"动没动" */}
      {status === "RUNNING" && commits > 0 && (
        <span className="status-meta">已解析 {commits} 条</span>
      )}
    </div>
  );
}

/**
 * 仓库列表（Figma 画框 1）。
 *
 * 列：ID / 仓库（名称+路径双行）/ 默认分支 / 已采集提交 / 高风险提交 /
 * 最近同步 / 分析状态 / 操作。高风险数与最近同步时间由 API-02 提供。
 */
export function RepositoryTable({
  items,
  onOpenRiskList,
  onResync,
  now = Date.now(),
}: RepositoryTableProps) {
  const columns: ColumnsType<Repository> = [
    {
      title: "ID",
      dataIndex: "id",
      width: 56,
      className: "num-cell",
      render: (id: number) => <span className="muted">#{id}</span>,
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
      width: 96,
      render: (branch: string | null) =>
        branch ? <span className="branch-pill">{branch}</span> : <span className="muted">—</span>,
    },
    {
      title: "已采集提交",
      dataIndex: "commits",
      // 5 个字（约 63px）+ 左右内边距 28px + 与相邻 5 字表头的留白。
      // 124 时两列表头只隔 28px，读起来像一整串「已采集提交 高风险提交」
      width: 108,
      // 不设 align（统一左对齐）：数值右对齐虽是通用规范，但本表数值仅 0–600，
      // 右对齐带来的比较优势有限，却让表头一行出现三种对齐方式——
      // 而 5 字表头右对齐后会紧贴相邻列的表头，读起来像一整串文字。
      className: "num-cell",
      render: (commits: number) => commits,
    },
    {
      title: "高风险提交",
      dataIndex: "high_risk_commits",
      width: 108,
      className: "num-cell",
      render: (count: number) =>
        count > 0 ? <span className="text-danger">{count}</span> : <span className="muted">0</span>,
    },
    {
      title: "最近同步",
      dataIndex: "last_analyzed_at",
      width: 158,
      className: "time-cell",
      render: (value: string | null) =>
        value ? formatDateTime(value) : <span className="muted">尚未同步</span>,
    },
    {
      title: "分析状态",
      dataIndex: "status",
      // 加宽：原 100px 放不下「条纹进度条 + 已等待 N 天」两行内容
      width: 168,
      render: (status: RepoStatus, repo) => (
        <StatusCell
          status={status}
          createdAt={repo.created_at}
          now={now}
          commits={repo.commits}
        />
      ),
    },
    {
      title: "操作",
      key: "actions",
      // 固定宽度：三个链接文字的总宽 + 间距。给足即可，
      // 不要再让它吸收余量——那会让右侧空出一大片。
      width: 196,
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
      // fixed：宽度按声明的列宽分配，弹性列吸收余量。
      // auto 会让浏览器按内容猜宽度，长路径与短文本混在一起时列宽忽宽忽窄。
      tableLayout="fixed"
      // 1220：固定列合计 1040，低于此宽度改为横向滚动，
      // 而不是继续压缩「仓库」列（再窄 owner/repo 与 URL 都会截断难看）
      scroll={{ x: 1000 }}
    />
  );
}
