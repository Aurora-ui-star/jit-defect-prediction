/**
 * 数据集页的接口封装（变更 `add-dataset-console`）。
 *
 * 契约唯一依据：`openspec/changes/add-dataset-console/design.md`「接口契约」节。
 * 字段名与可空性以那份文件为准；要改字段先改规格，不要先改这里。
 *
 * 单独成文件而不是并入 `types.ts` / `commits.ts`：PR #44 正在改那两个文件，
 * 分开可以避免不必要的合并冲突。
 */

import { apiDownload, apiGet, apiPost } from "./client";
import type { DownloadResult } from "./client";

/** 特征集类型，与后端 `FeatureSet` 取值一致。 */
export type FeatureSet = "kamei14" | "kamei14+semantic";

/** 14 维特征的取值：取不到时为 null（**不填 0**）。 */
export type FeatureValues = Record<string, number | string | boolean | null>;

/** 一条样本。`label` 为 null 表示**未标注**，与「未引入缺陷」是两件事。 */
export interface SampleItem {
  commit_hash: string;
  author: string | null;
  committed_at: string;
  label: boolean | null;
  features: FeatureValues;
}

export interface SamplePage {
  total: number;
  page: number;
  size: number;
  items: SampleItem[];
}

/** 样本统计。`positive_rate` 在 `labeled = 0` 时为 null，不是 0。 */
export interface SampleStats {
  total: number;
  labeled: number;
  defects: number;
  positive_rate: number | null;
  duplicates: number;
  missing: number;
  inconsistent: number;
  last_cleaning_at: string | null;
}

/** 一个分桶；`to` 为开区间上界（最后一桶含）。 */
export interface DistributionBin {
  from: number;
  to: number;
  count: number;
}

export interface FeatureDistribution {
  feature: string;
  stage: "before" | "after";
  /** 未清洗时 `after` 返回 false 与 reason，而不是空 bins */
  available: boolean;
  reason: string | null;
  total: number;
  bins: DistributionBin[];
}

/** 使某条提交被标记为引入缺陷的修复提交。 */
export interface FixCommit {
  commit_hash: string;
  committed_at: string;
  author: string | null;
  changed_lines: number;
}

export interface SzzTrace {
  commit_hash: string;
  labeled: boolean;
  is_defect_introducing: boolean | null;
  defect_type: string | null;
  fix_commits: FixCommit[];
}

export interface LabelBucket {
  period: string;
  total: number;
  labeled: number;
  defects: number;
  /** 该期无已标注样本时为 null，页面须显示「无数据」而不是 0% */
  positive_rate: number | null;
}

export interface LabelStats {
  granularity: "year" | "month";
  buckets: LabelBucket[];
}

/** 清洗步骤标识，与后端一致。 */
export type CleaningStep = "dedupe" | "drop_missing" | "resolve_inconsistent" | "normalize";

/** 归一化前后统计：区间来自「当前未排除样本」，仅用于展示这一步做了什么。 */
export interface FeatureNormalization {
  min: number;
  max: number;
  mean_before: number;
  std_before: number;
  mean_after: number;
  std_after: number;
}

export interface CleaningNormalization {
  method: string;
  scope: string;
  samples: number;
  features: Record<string, FeatureNormalization>;
}

export interface CleaningResult {
  /** 本次实际执行的步骤 */
  steps: CleaningStep[];
  before: { total: number; labeled: number; defects: number; inconsistent?: number };
  after: { total: number; labeled: number; defects: number; inconsistent?: number };
  /** 勾选「归一化处理」时才有 */
  normalization?: CleaningNormalization | null;
  executed_at: string;
}

export interface SampleQuery {
  page?: number;
  size?: number;
  featureSet?: FeatureSet;
  labeledOnly?: boolean;
}

/** 样本分页查询。 */
export function fetchSamples(
  repositoryId: number,
  query: SampleQuery = {},
): Promise<SamplePage> {
  const params = new URLSearchParams({
    page: String(query.page ?? 1),
    size: String(query.size ?? 20),
    feature_set: query.featureSet ?? "kamei14",
    labeled_only: String(query.labeledOnly ?? false),
  });
  return apiGet<SamplePage>(`/repositories/${repositoryId}/samples?${params.toString()}`);
}

/** 样本统计（四个数字 + 三个可清理量）。 */
export function fetchSampleStats(
  repositoryId: number,
  featureSet: FeatureSet = "kamei14",
): Promise<SampleStats> {
  const params = new URLSearchParams({ feature_set: featureSet });
  return apiGet<SampleStats>(
    `/repositories/${repositoryId}/sample-stats?${params.toString()}`,
  );
}

/** 某特征在清洗前 / 后的分布；两次调用必须传同一组 bins 才能直接对比。 */
export function fetchFeatureDistribution(
  repositoryId: number,
  feature: string,
  stage: "before" | "after",
  bins = 10,
): Promise<FeatureDistribution> {
  const params = new URLSearchParams({
    feature,
    stage,
    bins: String(bins),
  });
  return apiGet<FeatureDistribution>(
    `/repositories/${repositoryId}/feature-distribution?${params.toString()}`,
  );
}

/** 按需执行清洗；只执行 steps 里列出的步骤。 */
export function runCleaning(
  repositoryId: number,
  steps: CleaningStep[],
): Promise<CleaningResult> {
  return apiPost<CleaningResult>(`/repositories/${repositoryId}/clean`, { steps });
}

/** 查询某条提交的 SZZ 标注溯源。 */
export function fetchSzzTrace(
  commitHash: string,
  repositoryId?: number,
): Promise<SzzTrace> {
  const suffix = repositoryId === undefined ? "" : `?repository_id=${repositoryId}`;
  return apiGet<SzzTrace>(`/commits/${encodeURIComponent(commitHash)}/szz${suffix}`);
}

/** 按年的标签分布（正例率）。 */
export function fetchLabelStats(
  repositoryId: number,
  granularity: "year" | "month" = "year",
): Promise<LabelStats> {
  const params = new URLSearchParams({ granularity });
  return apiGet<LabelStats>(`/repositories/${repositoryId}/label-stats?${params.toString()}`);
}

/** 导出当前仓库、当前特征集的样本 CSV。 */
export function exportSamples(
  repositoryId: number,
  featureSet: FeatureSet,
  format: "csv" | "xlsx" = "csv",
): Promise<DownloadResult> {
  const params = new URLSearchParams({ feature_set: featureSet });
  if (format !== "csv") params.set("format", format);
  return apiDownload(`/repositories/${repositoryId}/samples/export?${params.toString()}`, {
    fallbackFilename: `samples_${repositoryId}_${featureSet.replace("+", "_")}.${format}`,
    countHeader: "X-Sample-Count",
  });
}
