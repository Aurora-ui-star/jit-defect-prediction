/** API-03：查询某仓库的风险提交列表。契约见《产品设计文档》2.5。 */

import { apiDownload, apiGet, apiPost, apiUpload } from "./client";
import type { DownloadResult } from "./client";
import type { ModelScope, RiskListQuery, RiskPredictionPage } from "./types";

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
): Promise<DownloadResult> {
  const params = new URLSearchParams();
  if (query.sort) params.set("sort", query.sort);
  if (query.risk_level) params.set("risk_level", query.risk_level);
  const search = params.toString();
  const path = `/repositories/${repositoryId}/predictions/export${search ? `?${search}` : ""}`;
  return apiDownload(path, {
    fallbackFilename: `risk_commits_${repositoryId}.csv`,
    countHeader: "X-Risk-Count",
  });
}

/** A6：用指定模型预测指定仓库（跨仓库预测）。 */
export interface PredictionRunResult {
  repository_id: number;
  model_run_id: number;
  model_name: string;
  model_source_repository_id: number | null;
  model_scope: ModelScope;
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

/**
 * 用上传的 CSV 做预测。
 *
 * 场景：手头只有一份「还没打标签」的提交清单或导出样本，想在入库前先看看
 * 模型判出来的风险分布。
 *
 * 契约（PR #89 已实现）：
 * - 请求：`POST /predictions/upload`，`multipart/form-data`，
 *   字段 `file`（CSV）、`model_run_id`；
 * - CSV 必须含 `commit_hash` 与 Kamei 14 维特征（短名 `NS`…`NUC`
 *   或列名 `f1_ns`…`f14_nuc` 都认）；
 * - **只支持 Kamei 14 维特征集训练的模型**。语义特征没法从 CSV 提供，
 *   选到语义模型会返回 `FEATURE_SET_MISMATCH`；
 * - 返回：`PredictionUploadResult`，含逐行概率与整体分布，不写入数据库。
 */
export interface PredictionUploadRow {
  commit_hash: string;
  risk_probability: number;
  risk_level: string;
  /** 该提交在库中对应的仓库；CSV 里的提交不存在时为 null/undefined */
  repository_id?: number | null;
}

export interface PredictionUploadResult {
  model_run_id: number;
  model_name: string;
  feature_set: string;
  predicted: number;
  skipped: number;
  high_risk: number;
  rows: PredictionUploadRow[];
}

export const PREDICTION_UPLOAD_READY = true;

export function runPredictionFromCsv(
  file: File,
  modelRunId: number,
): Promise<PredictionUploadResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("model_run_id", String(modelRunId));
  return apiUpload<PredictionUploadResult>("/predictions/upload", form, null);
}
