import { RISK_LABELS, SUSPICION_LABELS } from "../utils/risk";
import type { RiskLevel } from "../utils/risk";

/**
 * 等级标签：颜色与文字都由 risk 模块统一定义，避免各页面各写一套。
 *
 * `kind="verdict"`（默认）用于提交级缺陷结论（有缺陷 / 无缺陷）；
 * `kind="suspicion"` 用于行级可疑度（高可疑 / 中可疑 / 低可疑），
 * 两者不能混用——行级提示不代表该行真的有缺陷。
 */
export function RiskLevelTag({
  level,
  kind = "verdict",
}: {
  level: RiskLevel;
  kind?: "verdict" | "suspicion";
}) {
  const label = (kind === "suspicion" ? SUSPICION_LABELS : RISK_LABELS)[level];
  return <span className={`tag tag-${level.toLowerCase()}`}>{label}</span>;
}
