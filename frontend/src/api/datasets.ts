/** API-07：导入公开缺陷数据集。契约见《产品设计文档》2.9。 */

import { apiGet, apiPost, apiUpload } from "./client";
import type { DatasetImportRequest, ImportedDataset } from "./types";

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
