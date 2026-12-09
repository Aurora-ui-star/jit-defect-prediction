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

/** 一条已入库的公开数据集样本。`features` 为 14 维特征，缺特征时为空对象。 */
export interface DatasetSampleRow {
  commit_hash: string;
  is_defect_introducing: boolean | null;
  /** 作者：后端暂未返回时，列内显示「—」。 */
  author?: string | null;
  committed_at?: string | null;
  features?: Record<string, number | string | boolean | null>;
}

/** 兼容旧命名：公开数据集管理器沿用该名字。 */
export type DatasetSampleItem = DatasetSampleRow;

export interface DatasetSamplePage {
  total: number;
  page: number;
  size: number;
  items: DatasetSampleRow[];
}

/** 分页查询某个上传数据集解析出的样本。 */
export function fetchDatasetSamples(
  datasetId: number,
  page = 1,
  size = 20,
): Promise<DatasetSamplePage> {
  return apiGet<DatasetSamplePage>(`/datasets/${datasetId}/samples?page=${page}&size=${size}`);
}

export function deleteDataset(datasetId: number): Promise<{ deleted: number }> {
  return apiDelete<{ deleted: number }>(`/datasets/${datasetId}`);
}
