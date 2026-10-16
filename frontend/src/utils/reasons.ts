/** 风险因素贡献图的取值转换。纯函数，便于单测。 */

import type { RiskFactor } from "../api/types";

export interface ContributionItem {
  feature: string;
  value: number | string | boolean;
  contribution: number;
  description: string;
  /** 相对最大绝对贡献的比例，0~1，用于条形宽度 */
  ratio: number;
  /** 是否为正贡献（推高缺陷概率） */
  positive: boolean;
}

/**
 * 把风险因素转换为可直接渲染的条形项。
 *
 * 处理口径：
 * - 按贡献度的**绝对值**降序排列——影响最大的排在最前，便于评审员先看重点；
 * - 以最大绝对值为基准归一化到 0~1，避免绝对值过小导致条形不可见；
 * - 保留贡献度的正负方向：SHAP 值可能为负（该特征降低了缺陷概率），
 *   界面需要区分「推高风险」与「降低风险」，不能一律当正数画。
 *
 * 全部贡献度为 0 或含非法值时，比例统一归 0 而不是产生 NaN/Infinity。
 */
export function toContributionBars(factors: RiskFactor[] | null | undefined): ContributionItem[] {
  if (!factors || factors.length === 0) return [];

  const valid = factors.map((factor) => {
    const value = Number(factor.contribution);
    return { factor, contribution: Number.isFinite(value) ? value : 0 };
  });

  const maxAbs = Math.max(...valid.map((item) => Math.abs(item.contribution)));

  return valid
    .slice()
    .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
    .map(({ factor, contribution }) => ({
      feature: factor.feature,
      value: factor.value,
      contribution,
      description: factor.description,
      ratio: maxAbs > 0 ? Math.abs(contribution) / maxAbs : 0,
      positive: contribution >= 0,
    }));
}

/** 把贡献度格式化为带符号的定点小数，便于在条形旁标注数值。 */
export function formatContribution(contribution: number): string {
  if (!Number.isFinite(contribution)) return "—";
  const fixed = contribution.toFixed(3);
  // 先确认有小数点再去尾随零，否则 10.000 会被裁成 1
  const text = fixed.includes(".") ? fixed.replace(/0+$/, "").replace(/\.$/, "") : fixed;
  return contribution > 0 ? `+${text}` : text;
}
