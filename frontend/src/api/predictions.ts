/** API-03：查询某仓库的风险提交列表。契约见《产品设计文档》2.5。 */

import { apiGet } from "./client";
import type { RiskListQuery, RiskPredictionPage } from "./types";

/** 列表默认每页条数，与后端分页约定一致。 */
export const DEFAULT_PAGE_SIZE = 20;

/**
 * 把查询参数拼成查询串。
 *
 * 只为「已设置」的参数生成键值：未设置的分页参数交给后端用默认值，
 * 未设置的筛选条件不能传空串（后端按枚举校验，空串会被判为非法值）。
 */
export function buildListQuery(query: RiskListQuery): string {
  const params = new URLSearchParams();
  if (query.sort) params.set("sort", query.sort);
  if (query.risk_level) params.set("risk_level", query.risk_level);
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
