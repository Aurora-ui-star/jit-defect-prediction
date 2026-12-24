import { Button, Table, Tooltip } from "antd";
import type { ColumnsType } from "antd/es/table";

import type { Repository, RepoStatus } from "../api/types";
import { STATUS_COLOR } from "../theme/tokens";
import { repoMilestones, repoProgressPercent } from "../utils/repositoryProgress";
import { progressViewOf } from "../utils/analysisProgress";
import { LabelWithTip } from "./HelpTip";
import { formatDateTime } from "../utils/format";
import { featureSetLabel } from "../utils/featureSet";
import { REPO_STATUS_LABELS } from "../utils/repositories";

interface RepositoryTableProps {
  items: Repository[];
  /** 点击「查看提交」时回调；仅对已完成的仓库可用 */
  onOpenRiskList: (repositoryId: number) => void;
  /** 触发一次重新分析（同步）；未提供时不展示该操作 */
  onResync?: (repositoryId: number) => void;
  /** 删除仓库及其关联数据；未提供时按钮禁用 */
  onDelete?: (repositoryId: number) => void;
  /** 停止正在进行的分析；未提供时不展示该按钮 */
  onCancel?: (repositoryId: number) => void;
  /**
   * 当前时间戳，用于判断解析中的任务是否已经卡住。
   *
   * 由外部注入而非组件内部取 Date.now()：列表页每 2 秒轮询一次并重渲染，
   * 传入新值即可让判断跟着走；测试里也能固定时间。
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
 * 状态列：状态词 + 分析进度。
 *
 * 只留一根进度条。原来这里还有一根解析进度（worker 节流写库的 `progress_*`），
 * 两根挨在一起时读起来像同一件事的两种画法，多数人分不清哪根是任务进度、
 * 哪根是整体完成度。而解析进度只在「解析中」这一小段时间里有信息量，
 * 其余状态都是满格或空条，占位远大于价值。
 *
 * 解析过程本身没有丢：状态词仍会显示排队中 / 解析中 / 已完成 / 失败，
 * 分析进度里的第 2 步「解析完成」也直接反映这件事。真要追细节，
 * 点开分析进度的弹层能看到每一步的达成条件。
 *
 * 分析进度按仓库计算，跟着这一行走。挂在侧栏时是全站口径，
 * 看哪个仓库都显示同一个数字，看不出手上这个仓库走到哪。
 */
function StatusCell({ repo, now }: { repo: Repository; now: number }) {
  const view = progressViewOf(repo, now);
  const milestones = repoMilestones(repo);
  const percent = repoProgressPercent(milestones);
  const doneCount = milestones.filter((item) => item.done).length;

  const detail = (
    <div className="status-flow-detail">
      <p className="status-flow-detail-head">
        分析共 {milestones.length} 步，已完成 {doneCount} 步。
        {percent === 100 ? "解析已完成，样本可以拿去训练。" : "每一步都按实际数据判定。"}
      </p>
      <ol className="status-flow-steps">
        {milestones.map((item, index) => (
          <li key={item.key} className={item.done ? "is-done" : undefined}>
            <span className="status-flow-step-index">{index + 1}</span>
            <span className="status-flow-step-copy">
              <strong>{item.label}</strong>
              <span>{item.hint}</span>
            </span>
          </li>
        ))}
      </ol>
    </div>
  );

  return (
    <div className="status-cell" style={{ color: STATUS_COLOR[repo.status] }}>
      <span className="status-dot">
        {REPO_STATUS_LABELS[repo.status]}
        {/* 不画进度条了，但「慢」和「死」还是要能分辨：
            卡住时只提示一句，不恢复整根条与百分比 */}
        {view.stale && <span className="status-stale">可能已停止</span>}
      </span>

      <Tooltip title={detail} placement="left" overlayClassName="status-flow-tip">
        <span
          className="status-flow"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-label={`分析进度 ${percent}%，已完成 ${doneCount} 步`}
        >
          <span className="status-flow-head">
            {/* 标签从「全流程」改「分析」：现在只算接入、解析、样本三步，
                训练与预测不在这里，再叫全流程就名不副实了 */}
            <span className="status-flow-label">分析</span>
            <strong className="status-flow-value">{percent}%</strong>
          </span>
          <span className="status-flow-track">
            <span className="status-flow-fill" style={{ width: `${percent}%` }} />
          </span>
        </span>
      </Tooltip>
    </div>
  );
}

/**
 * 仓库列表（Figma 画框 1）。
 *
 * 列：ID / 仓库（名称+路径双行）/ 分析分支 / 已采集提交 / 有缺陷提交 /
 * 最近同步 / 分析状态 / 操作。有缺陷数与最近同步时间由 API-02 提供。
 */
export function RepositoryTable({
  items,
  onOpenRiskList,
  onResync,
  onDelete,
  onCancel,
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
      width: 320,
      ellipsis: true,
      render: (url: string) => (
        <div className="cell-stack">
          <span className="cell-stack-main">{repoSlug(url)}</span>
          <span className="cell-stack-sub">{url}</span>
        </div>
      ),
    },
    {
      // 原来叫「默认分支」，名字容易让人以为可以在页面上切换分支。
      // 实际情况：接入仓库时不做分支选择，解析永远克隆该仓库的默认分支，
      // 这一列只是把「当初克隆的是哪条分支」显示出来，供事后核对。
      // 因此改名为「分析分支」，并加问号把这件事说清楚，避免误以为是可操作项。
      title: (
        <LabelWithTip
          label="分析分支"
          title="这一列是只读的"
        >
          <p>
            解析仓库时克隆的是<strong>该仓库的默认分支</strong>，这一列显示实际被分析的那条分支。
          </p>
          <p>页面不提供分支切换。换分支等于换一批提交，需要重新接入一个仓库。</p>
        </LabelWithTip>
      ),
      dataIndex: "default_branch",
      width: 108,
      align: "center",
      className: "repo-col-branch",
      render: (branch: string | null) =>
        branch ? <span className="branch-pill">{branch}</span> : <span className="muted">—</span>,
    },
    {
      title: "特征集",
      dataIndex: "feature_sets",
      width: 150,
      align: "center",
      render: (sets: string[] | undefined) => {
        const values = sets && sets.length > 0 ? sets : ["kamei14"];
        return (
          <span className="feature-set-cell">
            {values.map((value) => featureSetLabel(value)).join(" / ")}
          </span>
        );
      },
    },
    {
      title: "已采集提交",
      dataIndex: "commits",
      // 5 个字（约 63px）+ 左右内边距 28px + 与相邻 5 字表头的留白。
      // 124 时两列表头只隔 28px，读起来像一整串「已采集提交 有缺陷提交」
      width: 104,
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
      width: 104,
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
      // 加宽：要放「状态词 + 分析进度」两层内容
      width: 200,
      render: (_status: RepoStatus, repo) => <StatusCell repo={repo} now={now} />,
    },
    {
      title: "操作",
      key: "actions",
      // 固定宽度：解析中的行有四个链接（查看提交 / 同步 / 停止 / 移除），
      // 按最宽的那一行留位置，避免行内换行导致行高跳动。
      width: 268,
      align: "center",
      fixed: "right",
      // 全部左对齐（含本列）。为避免「同步 / 重新连接」宽度差把后面的
      // 「移除」顶得左右跳，给中间那个链接固定宽度，见 .row-actions-resync
      render: (_, repo) => (
        <div className="row-actions">
          <Button
            type="link"
            disabled={repo.status !== "DONE"}
            title={repo.status !== "DONE" ? "解析尚未完成" : undefined}
            onClick={() => onOpenRiskList(repo.id)}
          >
            查看提交
          </Button>
          <Button
            type="link"
            className="row-actions-resync"
            disabled={!onResync}
            onClick={() => onResync?.(repo.id)}
          >
            {/* Figma：失败的行显示「重新连接」，其余显示「同步」 */}
            {repo.status === "FAILED" ? "重新连接" : "同步"}
          </Button>
          {/* 只有排队中与解析中才可能停下来。已完成和已失败的行没有可停的任务，
              常驻一个灰按钮只会让操作列更挤。 */}
          {(repo.status === "RUNNING" || repo.status === "QUEUED") && onCancel && (
            <Button type="link" className="row-actions-cancel" onClick={() => onCancel(repo.id)}>
              停止
            </Button>
          )}
          <Button
            type="link"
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
      scroll={{ x: 1180 }}
    />
  );
}
