/** 风险等级映射，阈值与后端保持一致（见《产品设计文档》1.4 预测与解释）。 */

export type RiskLevel = "HIGH" | "MEDIUM" | "LOW";

export const RISK_THRESHOLDS = { high: 0.7, medium: 0.3 } as const;

export const RISK_LABELS: Record<RiskLevel, string> = {
  HIGH: "高风险",
  MEDIUM: "中风险",
  LOW: "低风险",
};

/** 按缺陷概率映射风险等级；边界值归入较高等级。 */
export function riskLevelOf(
  probability: number,
  high: number = RISK_THRESHOLDS.high,
  medium: number = RISK_THRESHOLDS.medium,
): RiskLevel {
  if (probability >= high) return "HIGH";
  if (probability >= medium) return "MEDIUM";
  return "LOW";
}

/** 把下拉框的值解析成风险等级；空值或非法值表示不筛选。 */
export function parseRiskLevel(value: string): RiskLevel | null {
  return value === "HIGH" || value === "MEDIUM" || value === "LOW" ? value : null;
}
