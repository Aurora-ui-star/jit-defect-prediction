/** 缺陷结论映射：概率 ≥ 0.5 判为「有缺陷」，否则「无缺陷」。
 *
 * 阈值口径见 `openspec/specs/risk-thresholds/spec.md`：判定只有两种结论，
 * 因此 `MEDIUM` 不再出现在提交级判定里——它只保留给行级可疑度（见 `SourceDiffViewer`）。
 */

export type RiskLevel = "HIGH" | "MEDIUM" | "LOW";

/** 全局默认缺陷阈值；后端可用 `JIT_DEFECT_THRESHOLD`、仓库可单独覆盖。 */
export const DEFECT_THRESHOLD = 0.5;

export const RISK_LABELS: Record<RiskLevel, string> = {
  HIGH: "有缺陷",
  MEDIUM: "中可疑",
  LOW: "无缺陷",
};

/** 行级可疑度映射：定位结果是「可疑行」而非「有缺陷的行」，三档都保留。 */
export const SUSPICION_LABELS: Record<RiskLevel, string> = {
  HIGH: "高可疑",
  MEDIUM: "中可疑",
  LOW: "低可疑",
};

/** 按缺陷概率给出结论；等于阈值时判为有缺陷（边界归入命中一侧）。 */
export function riskLevelOf(
  probability: number,
  threshold: number = DEFECT_THRESHOLD,
): RiskLevel {
  return probability >= threshold ? "HIGH" : "LOW";
}

/** 把下拉框的值解析成筛选用的结论；空值、`MEDIUM` 或非法值表示不筛选。 */
export function parseRiskLevel(value: string): RiskLevel | null {
  return value === "HIGH" || value === "LOW" ? value : null;
}
