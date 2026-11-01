/** API-07：导入公开缺陷数据集。契约见《产品设计文档》2.9。 */

import { apiPost } from "./client";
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
