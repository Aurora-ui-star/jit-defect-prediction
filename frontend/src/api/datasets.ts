/** API-07：导入与上传公开缺陷数据集。契约见《产品设计文档》2.9。 */

import { apiDelete, apiGet, apiPost, apiUpload } from "./client";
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

export interface DatasetSampleItem {
  commit_hash: string;
  is_defect_introducing: boolean | null;
  /**
   * 作者与提交时间。
   *
   * 后端当前只返回哈希与标签，这两个字段为可选：前端按「有就显示」处理，
   * 拿到 undefined 时列内显示「—」而不是整列消失——列消失会让用户以为
   * 这份数据集根本没有这些信息，而实际只是接口还没补。
   */
  author?: string | null;
  committed_at?: string | null;
  /** Kamei 14 维特征；后端补齐后即可在表格里直接展示（见待办清单）。 */
  features?: Record<string, number | null> | null;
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
): Promise<DatasetSamplePage> {
  const params = new URLSearchParams({ page: String(page), size: String(size) });
  return apiGet<DatasetSamplePage>(`/datasets/${datasetId}/samples?${params.toString()}`);
}

export function deleteDataset(datasetId: number): Promise<{ deleted: number }> {
  return apiDelete<{ deleted: number }>(`/datasets/${datasetId}`);
}
