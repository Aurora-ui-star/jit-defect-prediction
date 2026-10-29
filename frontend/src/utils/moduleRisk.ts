/**
 * 按模块风险分布的展示规则（纯函数，与 React 无关）。
 *
 * 单独成文件而非放在图表组件里：组件文件只导出组件，
 * 否则 `react-refresh/only-export-components` 会警告热更新失效。
 */

import { RISK_COLOR } from "../theme/tokens";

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

/**
 * 高风险占比 → 颜色。
 *
 * 复用团队既有的风险色体例（HIGH 红 / MEDIUM 橙 / LOW 绿），按占比**跳档**取值：
 * ≥50% 红、≥20% 橙、其余绿。
 *
 * 刻意不做线性渐变：「占比高但颜色浅」会被读成没问题。宁可跳档，
 * 也要让「这个模块的风险集中」一眼可见。
 */
export function riskColor(share: number): string {
  if (!Number.isFinite(share)) return RISK_COLOR.LOW;
  if (share >= 0.5) return RISK_COLOR.HIGH;
  if (share >= 0.2) return RISK_COLOR.MEDIUM;
  return RISK_COLOR.LOW;
}
