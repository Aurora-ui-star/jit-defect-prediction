/**
 * 分析进度的展示口径。
 *
 * ## 为什么是「不确定进度」而不是百分比
 *
 * 后端 `repository` 表只有 status（QUEUED / RUNNING / DONE / FAILED），
 * 没有 stage 也没有 done/total；`ingest.parse_and_persist` 在整个解析循环结束后
 * 才 `session.commit()`，所以解析途中的提交数对另一个连接不可见。
 *
 * 也就是说：**当前拿不到真实百分比**。硬编一个 30% → 70% 的假动画，
 * 会让用户以为系统知道进度，一旦卡在 45% 不动反而更难解释。
 *
 * 因此这里只做两件有真实依据的事：
 * 1. RUNNING 用「不确定进度条」（条纹流动）表示"在跑，但不知道还剩多少"；
 * 2. 用 created_at 算出**已等待/已运行时长**——这是真数据，且对排查最有用
 *    （排队 7 天一眼就知道 worker 没在消费队列）。
 */

/** 进度条的形态，由状态决定。 */
export type ProgressKind = "idle" | "indeterminate" | "complete" | "failed";

/** 各状态对应的进度条形态。 */
export function progressKindOf(status: string): ProgressKind {
  switch (status) {
    case "RUNNING":
      return "indeterminate";
    case "DONE":
      return "complete";
    case "FAILED":
      return "failed";
    default:
      // QUEUED 及其它未知状态：静止的空条
      return "idle";
  }
}

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/**
 * 把一段时长格式化为中文短语，只保留一个量级。
 *
 * 刻意不做「1 天 3 小时 20 分」这种精确写法：这一列只有 ~140px，
 * 而且用户要判断的是"是不是卡住了"，量级足够。
 */
export function formatElapsed(milliseconds: number): string {
  if (!Number.isFinite(milliseconds) || milliseconds < 0) return "";
  if (milliseconds < MINUTE) return "不到 1 分钟";
  if (milliseconds < HOUR) return `${Math.floor(milliseconds / MINUTE)} 分钟`;
  if (milliseconds < DAY) return `${Math.floor(milliseconds / HOUR)} 小时`;
  return `${Math.floor(milliseconds / DAY)} 天`;
}

/**
 * 计算「已等待 / 已运行」时长文案。
 *
 * - RUNNING：从 created_at 起算（后端没有 started_at，created_at 是唯一可用的起点；
 *   对刚接入的仓库两者几乎相同）
 * - QUEUED：同样从 created_at 起算，文案用「已等待」而非「已运行」
 * - DONE / FAILED：不显示（DONE 有「最近同步」列表达完成时间）
 *
 * @param createdAt 仓库创建时间（ISO 字符串）
 * @param now 当前时间，传入而非内部取 Date.now()，便于测试
 */
export function elapsedLabel(
  status: string,
  createdAt: string | null | undefined,
  now: number,
): string {
  if (!createdAt) return "";
  if (status !== "RUNNING" && status !== "QUEUED") return "";

  const start = Date.parse(createdAt);
  if (Number.isNaN(start)) return "";

  const text = formatElapsed(now - start);
  if (!text) return "";
  return status === "RUNNING" ? `已运行 ${text}` : `已等待 ${text}`;
}
