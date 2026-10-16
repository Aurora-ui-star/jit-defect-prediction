import type { RiskSort } from "../api/types";
import type { RiskLevel } from "../utils/risk";
import { parseRiskLevel } from "../utils/risk";
import { RISK_LEVEL_OPTIONS, RISK_SORT_OPTIONS, parseRiskSort } from "../utils/riskList";

interface RiskFilterBarProps {
  level: RiskLevel | null;
  sort: RiskSort;
  disabled?: boolean;
  onChangeLevel: (level: RiskLevel | null) => void;
  onChangeSort: (sort: RiskSort) => void;
}

/** 风险列表的筛选与排序控件。 */
export function RiskFilterBar({
  level,
  sort,
  disabled = false,
  onChangeLevel,
  onChangeSort,
}: RiskFilterBarProps) {
  return (
    <div className="filter-bar">
      <label className="filter-item" htmlFor="filter-risk-level">
        <span>风险等级</span>
        <select
          id="filter-risk-level"
          value={level ?? ""}
          disabled={disabled}
          onChange={(event) => onChangeLevel(parseRiskLevel(event.target.value))}
        >
          {RISK_LEVEL_OPTIONS.map((option) => (
            <option key={option.label} value={option.value ?? ""}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      <label className="filter-item" htmlFor="filter-sort">
        <span>排序</span>
        <select
          id="filter-sort"
          value={sort}
          disabled={disabled}
          onChange={(event) => onChangeSort(parseRiskSort(event.target.value))}
        >
          {RISK_SORT_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
