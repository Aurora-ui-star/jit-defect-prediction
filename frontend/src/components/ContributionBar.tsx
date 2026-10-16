import { formatContribution, toContributionBars } from "../utils/reasons";
import type { RiskFactor } from "../api/types";

interface ContributionBarProps {
  factors: RiskFactor[] | null | undefined;
}

/**
 * 风险因素贡献图。
 *
 * 用 CSS 条形图而非图表库实现：`frontend/package.json` 尚未引入 ECharts，
 * 而这里最多渲染 3–7 条因素（后端按贡献取 top N），用条状块已足够辨识；
 * 待 Sprint 2 引入图表库后，可在此组件内替换实现而不影响调用方。
 *
 * 正向贡献（推高缺陷概率）与负向贡献（降低缺陷概率）用不同颜色区分，
 * 避免把负值一律当成正数画。
 */
export function ContributionBar({ factors }: ContributionBarProps) {
  const items = toContributionBars(factors);

  if (items.length === 0) {
    return (
      <p className="muted">
        该提交暂无可用的风险因素归因数据，无法说明判断依据。
      </p>
    );
  }

  return (
    <ul className="contrib">
      {items.map((item) => (
        <li className="contrib-item" key={item.feature}>
          <div className="contrib-head">
            <span className="contrib-name">{item.feature}</span>
            <span
              className={item.positive ? "contrib-score is-pos" : "contrib-score is-neg"}
              title={item.positive ? "推高缺陷概率" : "降低缺陷概率"}
            >
              {formatContribution(item.contribution)}
            </span>
          </div>
          <div
            className="contrib-track"
            role="img"
            aria-label={`${item.feature} 贡献度 ${formatContribution(item.contribution)}`}
          >
            <span
              className={item.positive ? "contrib-fill is-pos" : "contrib-fill is-neg"}
              style={{ width: `${Math.round(item.ratio * 100)}%` }}
            />
          </div>
          {item.description && <p className="contrib-desc">{item.description}</p>}
        </li>
      ))}
    </ul>
  );
}
