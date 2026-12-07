/**
 * 分析进度的展示口径。
 *
 * 数据来源：API-02 返回的 `progress_done` / `progress_total` / `progress_percent` /
 * `progress_updated_at`，由 worker 在解析过程中节流写库（见后端 ingest.py）。
 *
 * ## 三种进度形态
 *
 * | 情形 | 形态 | 依据 |
 * | --- | --- | --- |
 * | 总量未知（克隆阶段） | 不确定（条纹流动） | `progress_percent` 为 null 且 status=RUNNING |
 * | 总量已知 | 确定百分比 | `progress_percent` 有值 |
 * | 排队 / 失败 / 完成 | 空条 / 短条 / 满条 | 由 status 决定 |
 *
 * `progress_percent` 为 null 时**绝不能当成 0%** —— "还不知道"和"一点没做"是两回事。
 */

/** 进度条的形态。 */
export type ProgressShape = "empty" | "determinate" | "indeterminate" | "complete" | "failed";

/**
 * 心跳超过这么久没有更新，就提示「可能已停止」。
 *
 * 取值依据：后端 `PROGRESS_EVERY_SECONDS = 1.0`，即正常情况下进度至少每秒刷新一次；
 * 解析单个超大提交（`git show --numstat` 很慢）时可能几十秒不动，所以留到 90 秒
 * 才开始怀疑，避免正常慢速解析被误报。
 */
export const STALE_AFTER_MS = 90_000;

export interface ProgressView {
  shape: ProgressShape;
  /** 0~100；不确定形态与空条为 null */
  percent: number | null;
  /**
   * 进度明细，显示在进度条下方，如「解析提交 42% · 1250 / 2000 条」。
   *
   * 刻意**不含状态词**（解析中 / 失败 / 排队中）：状态由 REPO_STATUS_LABELS
   * 单独渲染，两处各说各的才不会重复，也避免状态词被进度文案覆盖。
   */
  detail: string;
  /**
   * 任务心跳已经超过阈值没更新，很可能已经停了。
   *
   * 单独给出这个布尔值，是因为列表页不再画解析进度条，但「慢」与「死」
   * 仍然必须能分辨：解析中的仓库卡住时，用户要能看出是还在跑还是已经停了，
   * 否则只能干等。
   */
  stale: boolean;
}

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** 把时长格式化为中文短语，只保留一个量级。 */
export function formatElapsed(milliseconds: number): string {
  if (!Number.isFinite(milliseconds) || milliseconds < 0) return "";
  if (milliseconds < MINUTE) return "不到 1 分钟";
  if (milliseconds < HOUR) return `${Math.floor(milliseconds / MINUTE)} 分钟`;
  if (milliseconds < DAY) return `${Math.floor(milliseconds / HOUR)} 小时`;
  return `${Math.floor(milliseconds / DAY)} 天`;
}

/** 阶段的中文名。 */
export function stageLabel(stage: string | null | undefined): string {
  switch (stage) {
    case "CLONE":
      return "克隆中";
    case "PARSE":
      return "解析提交";
    case "LABEL":
      return "标注缺陷";
    case "FEATURE":
      return "计算特征";
    case "SEMANTIC":
      return "提取语义特征";
    case "TRAIN":
      return "训练模型";
    case "PREDICT":
      return "生成预测";
    default:
      return "分析中";
  }
}

/** 距今多久没更新；时间缺失或非法返回 null。 */
function staleAge(updatedAt: string | null | undefined, now: number): number | null {
  if (!updatedAt) return null;
  const ts = Date.parse(updatedAt);
  if (Number.isNaN(ts)) return null;
  return now - ts;
}

/** 距某个时间点的时长文案；缺失或非法返回空串。 */
function elapsedSince(iso: string | null | undefined, now: number): string {
  if (!iso) return "";
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "";
  return formatElapsed(now - ts);
}

/**
 * 计算进度视图。
 *
 * @param repo 仓库（只用到状态与进度字段）
 * @param now 当前时间戳，传入而非内部取 Date.now()，便于测试
 */
export function progressViewOf(
  repo: {
    status: string;
    stage?: string | null;
    progress_done?: number;
    progress_total?: number | null;
    progress_percent?: number | null;
    progress_updated_at?: string | null;
    created_at?: string;
  },
  now: number,
): ProgressView {
  const done = repo.progress_done ?? 0;
  const total = repo.progress_total ?? null;
  const percent = repo.progress_percent ?? null;

  if (repo.status === "DONE") {
    return { shape: "complete", percent: 100, detail: "", stale: false };
  }

  if (repo.status === "FAILED") {
    return { shape: "failed", percent: null, detail: "可点「重新连接」重试", stale: false };
  }

  /*
   * 用户主动停止。
   *
   * 不能落到最后的「等待开始」分支——那是给排队中的仓库用的，
   * 用户点了停止却看到「等待开始」会以为没停下来。
   * 也不用 failed 形态（红色）：取消不是故障。
   * 已经入库的提交是保留的，所以告诉用户停在哪一步、数据还在。
   */
  if (repo.status === "CANCELED") {
    const kept = done > 0 ? `已入库 ${done} 条提交保留，可点「同步」继续` : "可点「同步」重新开始";
    return { shape: "empty", percent: null, detail: kept, stale: false };
  }

  if (repo.status === "RUNNING") {
    // 心跳过久未更新 → 提示可能停止。这是「有真实功能」的关键：
    // 只有百分比没有心跳，用户无法区分「慢」与「死」。
    const staleMs = staleAge(repo.progress_updated_at, now);
    const stale = staleMs !== null && staleMs > STALE_AFTER_MS;
    const staleNote = stale ? `可能已停止（${formatElapsed(staleMs)} 无进展）` : "";

    if (percent === null) {
      // 克隆阶段：总提交数要等克隆完才知道，此时只能给不确定进度
      return {
        shape: "indeterminate",
        percent: null,
        detail: staleNote || `${stageLabel(repo.stage)} · 正在获取仓库数据…`,
        stale,
      };
    }

    const ratio = total ? `${done} / ${total} 条` : "";
    const head = `${stageLabel(repo.stage)} ${Math.round(percent)}%`;
    return {
      shape: "determinate",
      percent,
      detail: staleNote || (ratio ? `${head} · ${ratio}` : head),
      stale,
    };
  }

  // QUEUED 及未知状态
  const waited = elapsedSince(repo.created_at, now);
  return {
    shape: "empty",
    percent: null,
    detail: waited ? `已等待 ${waited}` : "等待开始",
    stale: false,
  };
}
