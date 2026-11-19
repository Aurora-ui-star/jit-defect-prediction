/** API-07：导入与上传公开缺陷数据集。契约见《产品设计文档》2.9。 */

import { apiDelete, apiGet, apiPost, apiUpload } from "./client";
import type {
  AvailableDataset,
  DatasetImportRequest,
  DatasetMatch,
  DatasetSampleStats,
  DatasetSamplesPage,
  ImportedDataset,
} from "./types";

/**
 * 前端可选的公开数据集。
 *
 * key 必须与后端注册表（`backend/app/offline/builtin_datasets.py`）一致；
 * 数据文件放在仓库根目录 `datasets/` 下，文件不存在时后端会返回质量校验错误。
 */
export const DATASET_OPTIONS = [
  {
    key: "kamei2013_jit",
    label: "Kamei JIT (2013)",
    hint: "经典 JIT 缺陷数据集，标签列为 is_buggy",
  },
  {
    key: "jit_defects4j",
    label: "JIT-Defects4J",
    hint: "基于 Defects4J 的 JIT 缺陷数据集",
  },
] as const;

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
  format: "csv" | "xlsx" = "csv",
): Promise<DatasetUploadResult> {
  const params = new URLSearchParams({ name });
  if (source?.trim()) params.set("source", source.trim());
  if (format !== "csv") params.set("format", format);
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
  rows_total: number;
  rows_invalid: number;
  rows_duplicate: number;
  positives: number;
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

export interface AvailableDatasetList {
  total: number;
  items: AvailableDataset[];
}

/** 查询后端已注册的公开数据集，以及对应文件是否已放到 datasets/ 目录。 */
export function fetchAvailableDatasets(): Promise<AvailableDatasetList> {
  return apiGet<AvailableDatasetList>("/datasets/available");
}

/** 分页查看某个数据集里真正落库的样本。 */
export function fetchDatasetSamples(
  datasetId: number,
  page = 1,
  size = 10,
): Promise<DatasetSamplesPage> {
  return apiGet<DatasetSamplesPage>(
    `/datasets/${datasetId}/samples?page=${page}&size=${size}`,
  );
}

/** 统计数据集样本与目标仓库提交的哈希匹配数。 */
export function fetchDatasetMatch(
  datasetId: number,
  repositoryId: number,
): Promise<DatasetMatch> {
  return apiGet<DatasetMatch>(
    `/datasets/${datasetId}/match?repository_id=${repositoryId}`,
  );
}

/** 查询数据集的标签/缺陷类型/项目分布，供训练页选择项目范围。 */
export function fetchDatasetStats(datasetId: number): Promise<DatasetSampleStats> {
  return apiGet<DatasetSampleStats>(`/datasets/${datasetId}/stats`);
}

/** 删除数据集登记；样本由数据库级联删除。 */
export function deleteDataset(datasetId: number): Promise<{ deleted: number }> {
  return apiDelete<{ deleted: number }>(`/datasets/${datasetId}`);
}
