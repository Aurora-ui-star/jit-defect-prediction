/** 风险列表页的视图逻辑：空状态判定与筛选选项。纯函数，便于单测。 */

import type { RiskLevel } from "./risk";
import type { RiskSort } from "../api/types";

/**
 * 列表无数据时的四种情形。
 *
 * 这三种「空」在界面上必须给出不同提示，否则用户无法区分
 * 「还没分析」「筛掉了」「翻过头了」——见 web-console 规格的三个 Scenario。
 */
export type EmptyKind =
  | "none"
  | "no-prediction"
  | "filtered-empty"
  | "page-out-of-range";

export interface RiskListSnapshot {
  /** 当前筛选条件下的总条数 */
  total: number;
  /** 当前页实际返回的条数 */
  itemCount: number;
  /** 当前生效的风险等级筛选；未筛选时为 null */
  filterLevel: RiskLevel | null;
}

/**
 * 判定列表的空状态。
 *
 * - 有数据 → `none`
 * - 无数据但总数大于 0 → 页码超出范围（分页越界）
 * - 总数 0 且带筛选 → 筛选结果为空
 * - 总数 0 且无筛选 → 该仓库尚无预测结果
 */
export function emptyKindOf(snapshot: RiskListSnapshot): EmptyKind {
  const { total, itemCount, filterLevel } = snapshot;
  if (itemCount > 0) return "none";
  if (total > 0) return "page-out-of-range";
  return filterLevel ? "filtered-empty" : "no-prediction";
}

/** 各空状态的界面提示文案。 */
export const EMPTY_MESSAGES: Record<Exclude<EmptyKind, "none">, string> = {
  "no-prediction": "该仓库暂无预测结果。离线分析任务完成后即可查看风险提交。",
  "filtered-empty": "没有符合当前筛选条件的提交，请调整筛选条件后重试。",
  "page-out-of-range": "当前页超出范围，请返回第一页查看。",
};

/** 缺陷结论筛选项：null 表示不筛选。只有「有缺陷 / 无缺陷」两项。 */
export const RISK_LEVEL_OPTIONS: ReadonlyArray<{ value: RiskLevel | null; label: string }> = [
  { value: null, label: "全部结论" },
  { value: "HIGH", label: "有缺陷" },
  { value: "LOW", label: "无缺陷" },
];

/** 排序选项，默认按缺陷概率降序（见规格「按概率降序展示」）。 */
export const RISK_SORT_OPTIONS: ReadonlyArray<{ value: RiskSort; label: string }> = [
  { value: "risk_desc", label: "缺陷概率降序" },
  { value: "time_desc", label: "提交时间降序" },
  // effort-aware：按「缺陷概率 / sqrt(改动行数 + 1)」排序，适合审查预算有限时使用。
  { value: "effort_aware", label: "审查效率降序" },
];

/** 列表默认排序。 */
export const DEFAULT_RISK_SORT: RiskSort = "risk_desc";

/** 把下拉框的值解析成排序方式；非法值回落到默认排序，避免下发后端不认的值。 */
export function parseRiskSort(value: string): RiskSort {
  if (value === "time_desc") return "time_desc";
  if (value === "effort_aware") return "effort_aware";
  return DEFAULT_RISK_SORT;
}
