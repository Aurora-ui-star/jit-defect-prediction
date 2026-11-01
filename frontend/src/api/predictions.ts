/** API-03：查询某仓库的风险提交列表。契约见《产品设计文档》2.5。 */

import { apiDownload, apiGet } from "./client";
import type { DownloadResult } from "./client";
import type { RiskListQuery, RiskPredictionPage } from "./types";

/** 列表默认每页条数，与后端分页约定一致。 */
export const DEFAULT_PAGE_SIZE = 20;

/**
 * 把查询参数拼成查询串。
 *
 * 只为「已设置」的参数生成键值：未设置的分页参数交给后端用默认值，
 * 未设置的筛选条件不能传空串（后端按枚举校验，空串会被判为非法值）。
 */
/**
 * 把「筛选条件」拼成查询串，**不含分页**。
 *
 * 列表与导出共用这一个函数：导出的行集必须等于当前列表，
 * 而两边各自拼一次参数，迟早会出现「列表筛了模块、导出忘了带」——
 * 那会让用户以为导出的全仓数据都属于该模块。
 */
export function buildFilterQuery(query: RiskListQuery): string {
  const params = new URLSearchParams();
  if (query.sort) params.set("sort", query.sort);
  if (query.risk_level) params.set("risk_level", query.risk_level);
  // 多值用 append 而不是 set：`set` 会把同名参数覆盖成最后一个，
  // 表现为「选了三个模块，只有最后一个生效」——而这种错在界面上看不出来，
  // 只有比对条数时才会发现对不上。
  for (const module of query.module ?? []) params.append("module", module);
  for (const period of query.period ?? []) params.append("period", period);
  // 只要有 period 就必须带 granularity：桶标识 `2026-W18` 按月解析会直接失败
  if (query.period && query.period.length > 0) {
    params.set("granularity", query.granularity ?? "month");
  }
  return params.toString();
}

/** 列表查询串 = 筛选条件 + 分页。 */
export function buildListQuery(query: RiskListQuery): string {
  const params = new URLSearchParams(buildFilterQuery(query));
  if (query.page !== undefined) params.set("page", String(query.page));
  if (query.size !== undefined) params.set("size", String(query.size));
  return params.toString();
}

/** 查询某仓库的风险提交列表。 */
export function fetchRiskPredictions(
  repositoryId: number,
  query: RiskListQuery = {},
): Promise<RiskPredictionPage> {
  const search = buildListQuery(query);
  const path = `/repositories/${repositoryId}/predictions${search ? `?${search}` : ""}`;
  return apiGet<RiskPredictionPage>(path);
}

/**
 * 导出风险清单 CSV（任务 7.11 / 8.6）。
 *
 * 筛选参数与列表接口同名同义，**行集与当前列表严格一致**；导出不分页，
 * 所以不传 page / size——传了后端也会忽略，这里直接不传以免误读。
 */
export function exportRiskList(
  repositoryId: number,
  query: RiskListQuery = {},
): Promise<DownloadResult> {
  // 复用 buildFilterQuery：导出与列表用同一份筛选拼装，
  // 不存在「某天给列表加了新筛选却忘了给导出加」的可能
  const search = buildFilterQuery(query);
  const path = `/repositories/${repositoryId}/predictions/export${search ? `?${search}` : ""}`;
  return apiDownload(path, {
    fallbackFilename: `risk_commits_${repositoryId}.csv`,
    countHeader: "X-Risk-Count",
  });
}
