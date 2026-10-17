/** 展示用的数据转换。纯函数，便于单测。 */

/** 固定按东八区渲染时间，避免结果随运行环境的时区变化。 */
const DATE_TIME_FORMATTER = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/** 无法解析的时间展示为占位符，而不是 "Invalid Date"。 */
export const UNKNOWN_TEXT = "—";

/**
 * 把后端的 ISO 8601 时间格式化为「YYYY-MM-DD HH:mm」。
 * 输入无法解析时返回 {@link UNKNOWN_TEXT}，不抛错。
 */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return UNKNOWN_TEXT;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return UNKNOWN_TEXT;

  const parts = DATE_TIME_FORMATTER.formatToParts(date);
  const pick = (type: Intl.DateTimeFormatPartTypes): string =>
    parts.find((part) => part.type === type)?.value ?? "";
  return `${pick("year")}-${pick("month")}-${pick("day")} ${pick("hour")}:${pick("minute")}`;
}

/**
 * 把 0~1 的缺陷概率格式化为百分数（保留一位小数）。
 * 非有限值返回 {@link UNKNOWN_TEXT}。
 */
export function formatProbability(probability: number | null | undefined): string {
  if (probability === null || probability === undefined) return UNKNOWN_TEXT;
  if (!Number.isFinite(probability)) return UNKNOWN_TEXT;
  return `${(probability * 100).toFixed(1)}%`;
}

/** 空作者名展示为占位符，避免表格出现空白单元格。 */
export function formatAuthor(author: string | null | undefined): string {
  const trimmed = author?.trim();
  return trimmed ? trimmed : UNKNOWN_TEXT;
}

/**
 * 按总条数与每页条数计算总页数；无数据或每页条数非法时返回 0 页。
 */
export function totalPages(total: number, size: number): number {
  if (!Number.isFinite(total) || !Number.isFinite(size) || size <= 0 || total <= 0) return 0;
  return Math.ceil(total / size);
}
