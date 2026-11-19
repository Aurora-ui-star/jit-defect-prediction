/** API-07：导入与上传公开缺陷数据集。契约见《产品设计文档》2.9。 */

import { apiDownload, apiGet, apiPost, apiUpload } from "./client";
import type { DownloadResult } from "./client";
import type {
  FeatureDistribution,
  FeatureValues,
  LabelStats,
  SampleStats,
} from "./samples";
import type { DatasetImportRequest, ImportedDataset } from "./types";

/** 导入一个受支持的公开数据集（API-07）。 */
export function importDataset(payload: DatasetImportRequest): Promise<ImportedDataset> {
  return apiPost<ImportedDataset>("/datasets/import", payload);
}

export interface UploadedDatasetRecord {
  id: number;
  dataset_key: string;
  name: string;
  source_url: string | null;
  label_scheme: string | null;
  sample_count: number;
  quality_note: string;
}

export interface DatasetUploadQuality {
  rows: number;
  valid: number;
  invalid: number;
  duplicates: number;
  positives: number;
  /** 同时具备标签、提交时间与 14 维特征的样本数；只有这些能参与训练 */
  trainable?: number;
  quality_note: string;
}

export interface DatasetUploadResult {
  dataset: UploadedDatasetRecord;
  quality: DatasetUploadQuality;
}

/** 上传两列 CSV（commit_hash / is_defect_introducing）并返回质量结论。 */
export function uploadDatasetCsv(
  file: File,
  name: string,
  source?: string,
): Promise<DatasetUploadResult> {
  const params = new URLSearchParams({ name });
  if (source?.trim()) params.set("source", source.trim());
  return apiUpload<DatasetUploadResult>(
    `/datasets/upload?${params.toString()}`,
    file,
    file.type || "text/csv; charset=utf-8",
  );
}

/** 一条已登记数据集的列表摘要。 */
export interface DatasetSummary {
  id: number;
  dataset_key: string;
  name: string;
  source_url: string | null;
  label_scheme: string | null;
  /** 已入库样本数 */
  sample_count: number;
  quality_note: string | null;
  imported_at: string;
}

export interface DatasetList {
  total: number;
  items: DatasetSummary[];
}

/**
 * 查询已登记数据集（`GET /datasets`）。
 *
 * 训练页用它列出可选的标签来源；后端按登记时间倒序返回，空库返回空列表。
 */
export function fetchDatasets(): Promise<DatasetList> {
  return apiGet<DatasetList>("/datasets");
}

/** 数据集样本：提交标识、标签、提交时间与 14 维特征。 */
export interface DatasetSampleItem {
  commit_hash: string;
  label: boolean | null;
  committed_at: string | null;
  features: FeatureValues;
}

export interface DatasetSamplePage {
  total: number;
  page: number;
  size: number;
  items: DatasetSampleItem[];
}

export function fetchDatasetSamples(
  datasetId: number,
  page: number,
  size: number,
  labeledOnly = false,
): Promise<DatasetSamplePage> {
  const params = new URLSearchParams({
    page: String(page),
    size: String(size),
    ...(labeledOnly ? { labeled_only: "true" } : {}),
  });
  return apiGet<DatasetSamplePage>(
    `/datasets/${datasetId}/samples?${params.toString()}`,
  );
}

export function fetchDatasetStats(datasetId: number): Promise<SampleStats> {
  return apiGet<SampleStats>(`/datasets/${datasetId}/sample-stats`);
}

export function fetchDatasetLabelStats(datasetId: number): Promise<LabelStats> {
  return apiGet<LabelStats>(`/datasets/${datasetId}/label-stats`);
}

export function fetchDatasetFeatureDistribution(
  datasetId: number,
  feature: string,
  bins = 10,
): Promise<FeatureDistribution> {
  const params = new URLSearchParams({ feature, bins: String(bins) });
  return apiGet<FeatureDistribution>(
    `/datasets/${datasetId}/feature-distribution?${params.toString()}`,
  );
}

export function exportDatasetSamples(datasetId: number): Promise<DownloadResult> {
  return apiDownload(`/datasets/${datasetId}/samples/export`, {
    fallbackFilename: `dataset_${datasetId}.csv`,
    countHeader: "X-Sample-Count",
  });
}
