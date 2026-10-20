import { useMemo } from "react";

import type { RiskFactor } from "../api/types";
import { formatContribution, toContributionBars } from "../utils/reasons";

interface ShapChartProps {
  factors: RiskFactor[] | null | undefined;
}

const MAX_ROWS = 7;

/**
 * SHAP 风险归因图（Figma 画框 3 中段）。
 *
 * 与 Figma 一致：**不使用红绿区分正负**，统一中性蓝灰；零轴垂直居中，
 * 向右为推高缺陷概率、向左为降低。左侧标签是「特征短名 + 中文含义」，
 * 右侧跟带符号的贡献值。
 *
 * 纯 SVG/CSS 实现——条数最多 7 行，无需引入图表库；趋势看板的真实图表
 * 才用 ECharts。
 */
export function ShapChart({ factors }: ShapChartProps) {
  const bars = useMemo(() => toContributionBars(factors).slice(0, MAX_ROWS), [factors]);

  if (bars.length === 0) {
    return (
      <p className="muted">该提交暂无可用的风险因素归因数据，无法说明判断依据。</p>
    );
  }

  // 左右各占最大绝对值的比例，零轴固定在中线；用对称布局避免正负条长度失真
  const maxAbs = Math.max(...bars.map((bar) => Math.abs(bar.contribution)), 0.0001);

  return (
    <div className="shap-chart">
      {bars.map((bar) => {
        const widthPct = (Math.abs(bar.contribution) / maxAbs) * 50;
        const positive = bar.contribution >= 0;
        const short = bar.feature.split(" ")[0];
        const label = bar.feature.slice(short.length).trim();

        return (
          <div className="shap-row" key={bar.feature}>
            <div className="shap-label" title={bar.feature}>
              <span className="shap-name">{short}</span>
              <span className="shap-meaning">{label}</span>
            </div>

            <div className="shap-axis" aria-hidden="true">
              <span className="shap-zero" />
              <span
                className="shap-bar"
                style={{
                  width: `${widthPct}%`,
                  left: positive ? "50%" : `${50 - widthPct}%`,
                }}
              />
            </div>

            <span className="shap-value">{formatContribution(bar.contribution)}</span>
          </div>
        );
      })}

      <div className="shap-legend">
        <span>← 降低缺陷概率</span>
        <span>推高缺陷概率 →</span>
      </div>
    </div>
  );
}
