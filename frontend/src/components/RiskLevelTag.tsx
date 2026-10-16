import { RISK_LABELS } from "../utils/risk";
import type { RiskLevel } from "../utils/risk";

/** 风险等级标签：颜色与文字都由 risk 模块统一定义，避免各页面各写一套。 */
export function RiskLevelTag({ level }: { level: RiskLevel }) {
  return <span className={`tag tag-${level.toLowerCase()}`}>{RISK_LABELS[level]}</span>;
}
