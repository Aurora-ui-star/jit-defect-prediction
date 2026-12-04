/**
 * 按模块风险分布的展示规则（纯函数，与 React 无关）。
 *
 * 单独成文件而非放在图表组件里：组件文件只导出组件，
 * 否则 `react-refresh/only-export-components` 会警告热更新失效。
 */

/**
 * 把 `high_risk_share`（0~1）格式化为百分比。
 *
 * 保留一位小数但去掉多余的 `.0`：`100%` 比 `100.0%` 读起来干净，
 * 而 `33.3%` 又需要那位小数。
 */
export function formatShare(share: number): string {
  if (!Number.isFinite(share)) return "0%";
  const pct = Math.round(share * 1000) / 10;
  return `${Number.isInteger(pct) ? pct : pct.toFixed(1)}%`;
}
