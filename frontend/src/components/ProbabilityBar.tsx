import { RISK_COLOR } from "../theme/tokens";
import type { RiskLevel } from "../utils/risk";

interface ProbabilityBarProps {
  /** 缺陷概率，0~1 */
  value: number;
  level: RiskLevel;
}

/**
 * 缺陷概率条形（Figma 画框 2 的「缺陷概率」列）。
 *
 * 左侧一条按比例填充的细条，右侧跟百分数；条与数字都随风险等级着色，
 * 让评审员不必逐个读数字就能看出哪几行最危险。
 */
export function ProbabilityBar({ value, level }: ProbabilityBarProps) {
  const clamped = Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0;
  const color = RISK_COLOR[level];

  return (
    <div className="prob-cell">
      <span className="prob-track" aria-hidden="true">
        <span
          className="prob-fill"
          style={{ width: `${Math.round(clamped * 100)}%`, background: color }}
        />
      </span>
      <span className="prob-value" style={{ color }}>
        {(clamped * 100).toFixed(0)}%
      </span>
    </div>
  );
}
