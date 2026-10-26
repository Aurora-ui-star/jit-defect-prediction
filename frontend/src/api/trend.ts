/** API-05：查询某仓库的缺陷引入趋势。契约见《产品设计文档》2.5。 */

import { apiGet } from "./client";
import type { TrendGranularity, TrendResponse } from "./types";

/** 默认观察月数，与后端 `DEFAULT_MONTHS` 保持一致。 */
export const DEFAULT_TREND_MONTHS = 12;
export const DEFAULT_TREND_WEEKS = 12;

/** 可选的观察窗口，供看板切换。 */
export const TREND_MONTH_OPTIONS = [6, 12, 24] as const;
export const TREND_WEEK_OPTIONS = [4, 12, 24] as const;

/** 查询某仓库按指定粒度（月 / 周）聚合的缺陷引入趋势。 */
export function fetchTrend(
  repositoryId: number,
  granularity: TrendGranularity = "month",
  window = granularity === "week" ? DEFAULT_TREND_WEEKS : DEFAULT_TREND_MONTHS,
) {
  const params =
    granularity === "week"
      ? `granularity=week&weeks=${window}`
      : `granularity=month&months=${window}`;
  return apiGet<TrendResponse>(`/repositories/${repositoryId}/trend?${params}`);
}
