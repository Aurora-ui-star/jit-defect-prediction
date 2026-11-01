/**
 * 时间桶标识的显示格式。
 *
 * 桶标识由后端给出，形如 `2026-05`（月）或 `2026-W18`（周）。趋势图的横轴
 * 空间紧张，只显示 `5月` / `W18` 就够了；但筛选控件里的下拉必须带上年份：
 * jgit 的 600 条提交横跨多年，同一个列表里会同时出现 `2025-05` 与 `2026-05`，
 * 只显示「5月」时两个选项长得一模一样，用户根本没法选。
 */

/** 把时间桶标识格式化成可读标签，带年份。 */
export function periodLabel(period: string): string {
  if (period.includes("-W")) {
    const [year, week] = period.split("-W");
    const weekNumber = Number(week);
    return Number.isFinite(weekNumber) ? `${year} 年第 ${weekNumber} 周` : period;
  }
  const [year, month] = period.split("-");
  const monthNumber = Number(month);
  return Number.isFinite(monthNumber) ? `${year} 年 ${monthNumber} 月` : period;
}

/** 把时间桶标识格式化成紧凑标签，用于空间极紧的位置（如图表轴）。 */
export function shortPeriodLabel(period: string): string {
  if (period.includes("-W")) {
    return `W${period.split("-W")[1]}`;
  }
  const month = Number(period.slice(5));
  return Number.isFinite(month) ? `${month}月` : period;
}
