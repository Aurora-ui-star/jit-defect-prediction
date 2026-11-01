import { Button, Table } from "antd";
import type { ColumnsType } from "antd/es/table";

import type { Repository, RepoStatus } from "../api/types";
import { STATUS_COLOR } from "../theme/tokens";
import { progressViewOf } from "../utils/analysisProgress";
import { formatDateTime } from "../utils/format";
import { REPO_STATUS_LABELS, repoSlug } from "../utils/repositories";

interface RepositoryTableProps {
  items: Repository[];
  /** 点击「查看提交」时回调；仅对已完成的仓库可用 */
  onOpenRiskList: (repositoryId: number) => void;
  /**
   * 点击「高风险提交」数字时回调。
   *
   * 那个红数字本来就该可点——用户看到「223」的第一反应是「是哪 223 条」。
   * 未提供时数字保持纯文本（保持既有测试与无障碍语义不变）。
   */
  onOpenHighRisk?: (repositoryId: number) => void;
  /** 触发一次重新分析（同步）；未提供时不展示该操作 */
  onResync?: (repositoryId: number) => void;
  /**
   * 点击「移除」时回调。
   *
   * 传整个仓库而不是 id：确认弹窗要显示地址与将删除的数据规模，
   * 让页面自己去 items 里再查一次既多余又可能查到过期数据。
   */
  onRemove?: (repo: Repository) => void;
  /**
   * 当前时间戳，用于计算「已等待 / 已运行」时长。
   *
   * 由外部注入而非组件内部取 Date.now()：列表页每 2 秒轮询一次并重渲染，
   * 传入新值即可让时长跟着走；测试里也能固定时间。
   */
  now?: number;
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
 * 各列宽度（百分比，合计 100）。
 *
 * 为什么用百分比而不是固定 px：
 * 原先只有「仓库」列不设宽度、靠 tableLayout="fixed" 吸收剩余空间。
 * 固定列合计 890px，而内容区约 1390px —— 于是「仓库」独吞了约 500px，
 * 在它右侧留下一大块空白，其余列则各自维持窄宽度挤在右半边，
 * 整行看起来「两头挤、中间空」。
 *
 * 改成百分比后，多出来的宽度按比例分摊到每一列，各列之间的间隔也随之均匀。
 * 合计必须恰好 100：少一点会留白，多一点浏览器会按比例压缩。
 */
const COLUMN_WIDTH = {
  id: "4%",
  repository: "22%",
  branch: "8%",
  commits: "9%",
  highRisk: "9%",
  lastSync: "14%",
  status: "15%",
  // 操作列必须最优先保足：「查看提交 / 同步 / 移除」三个链接
  // 加上各自的 7px 内边距，在 1390px 宽的容器里至少要 16%（约 222px）。
  // 给 11% 时「移除」会被挤出可视区 —— 单元格内容不换行，超出部分被裁掉。
  actions: "19%",
} as const;

/**
 * 仓库列表（Figma 画框 1）。
 *
 * 列：ID / 仓库（名称+路径双行）/ 默认分支 / 已采集提交 / 高风险提交 /
 * 最近同步 / 分析状态 / 操作。高风险数与最近同步时间由 API-02 提供。
 */
export function RepositoryTable({
  items,
  onOpenRiskList,
  onOpenHighRisk,
  onResync,
  onRemove,
  now = Date.now(),
}: RepositoryTableProps) {
  const columns: ColumnsType<Repository> = [
    {
      title: "ID",
      dataIndex: "id",
      width: COLUMN_WIDTH.id,
      className: "num-cell",
      render: (id: number) => <span className="muted">#{id}</span>,
    },
    {
      title: "仓库",
      dataIndex: "url",
      // 本列内容最长（owner/repo + 完整地址双行），占比给到最大
      width: COLUMN_WIDTH.repository,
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
      width: COLUMN_WIDTH.branch,
      render: (branch: string | null) =>
        branch ? <span className="branch-pill">{branch}</span> : <span className="muted">—</span>,
    },
    {
      title: "已采集提交",
      dataIndex: "commits",
      // 5 个字（约 63px）+ 左右内边距 28px + 与相邻 5 字表头的留白。
      // 124 时两列表头只隔 28px，读起来像一整串「已采集提交 高风险提交」
      width: COLUMN_WIDTH.commits,
      // 不设 align（统一左对齐）：数值右对齐虽是通用规范，但本表数值仅 0–600，
      // 右对齐带来的比较优势有限，却让表头一行出现三种对齐方式——
      // 而 5 字表头右对齐后会紧贴相邻列的表头，读起来像一整串文字。
      className: "num-cell",
      render: (commits: number) => commits,
    },
    {
      title: "高风险提交",
      dataIndex: "high_risk_commits",
      width: COLUMN_WIDTH.highRisk,
      className: "num-cell",
      render: (count: number, repo) =>
        count > 0 ? (
          onOpenHighRisk ? (
            // 做成可点的按钮：这是本表最想被点的地方
            <button
              type="button"
              className="high-risk-link"
              title={`查看这 ${count} 条高风险提交`}
              onClick={() => onOpenHighRisk(repo.id)}
            >
              {count}
            </button>
          ) : (
            <span className="text-danger">{count}</span>
          )
        ) : (
          <span className="muted">0</span>
        ),
    },
    {
      title: "最近同步",
      dataIndex: "last_analyzed_at",
      width: COLUMN_WIDTH.lastSync,
      className: "time-cell",
      render: (value: string | null) =>
        value ? formatDateTime(value) : <span className="muted">尚未同步</span>,
    },
    {
      title: "分析状态",
      dataIndex: "status",
      // 「解析中」需要两行：进度条 + 「解析提交 62% · 1250 / 2000 条」
      width: COLUMN_WIDTH.status,
      render: (_status: RepoStatus, repo) => <StatusCell repo={repo} now={now} />,
    },
    {
      title: "操作",
      key: "actions",
      // 容纳「查看提交 / 同步 / 移除」三个链接（各带 7px 内边距）
      width: COLUMN_WIDTH.actions,
      // 全部左对齐（含本列）。为避免「同步 / 重新连接」宽度差把后面的
      // 「移除」顶得左右跳，给中间那个链接固定宽度，见 .row-actions-resync
      render: (_, repo) => {
        // 分析中的仓库不能删：worker 此刻正在写这些表，后端也会拒绝
        // （REPO_ALREADY_ANALYZING）。这里先禁用，避免用户点了才被拒。
        const removeBlocked = repo.status === "RUNNING";
        return (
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
              disabled={!onRemove || removeBlocked}
              title={
                removeBlocked
                  ? "分析进行中，结束后才能移除"
                  : onRemove
                    ? "删除该仓库及其全部提交与预测"
                    : undefined
              }
              onClick={() => onRemove?.(repo)}
            >
              移除
            </Button>
          </div>
        );
      },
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
      // 最小总宽：百分比列在窄屏上会被等比压窄，低于 1080 就改为横向滚动
      scroll={{ x: 1080 }}
    />
  );
}
