/** API-03：查询某仓库的风险提交列表。契约见《产品设计文档》2.5。 */

import { apiDownload, apiGet, apiPost } from "./client";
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

/**
 * 导出风险清单 CSV（任务 7.11 / 8.6）。
 *
 * 筛选参数与列表接口同名同义，**行集与当前列表严格一致**；导出不分页，
 * 所以不传 page / size——传了后端也会忽略，这里直接不传以免误读。
 */
export function exportRiskList(
  repositoryId: number,
  query: Pick<RiskListQuery, "sort" | "risk_level"> = {},
  format: "csv" | "xlsx" = "csv",
): Promise<DownloadResult> {
  const params = new URLSearchParams();
  if (query.sort) params.set("sort", query.sort);
  if (query.risk_level) params.set("risk_level", query.risk_level);
  if (format !== "csv") params.set("format", format);
  const search = params.toString();
  const path = `/repositories/${repositoryId}/predictions/export${search ? `?${search}` : ""}`;
  return apiDownload(path, {
    fallbackFilename: `risk_commits_${repositoryId}.${format}`,
    countHeader: "X-Risk-Count",
  });
}

/** A6：用指定模型预测指定仓库（跨仓库预测）。 */
export interface PredictionRunResult {
  repository_id: number;
  model_run_id: number;
  model_name: string;
  model_source_repository_id: number | null;
  model_scope: "repo" | "global" | "cross";
  feature_set: string;
  predicted: number;
  created: number;
  updated: number;
  skipped: number;
}

export function runPrediction(payload: {
  model_run_id: number;
  repository_id: number;
}): Promise<PredictionRunResult> {
  return apiPost<PredictionRunResult>("/predictions/run", payload);
}
