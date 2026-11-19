/**
 * 训练页的接口封装（变更 `add-training-console`）。
 *
 * 契约唯一依据：`openspec/changes/add-training-console/design.md`「接口契约」节。
 * 要改字段先改规格，不要先改这里。
 */

import { apiGet, apiPost, apiPut } from "./client";
import type { FeatureSet } from "./samples";

/** 参数控件类型，决定前端渲染哪种输入。 */
export type ParamType = "int" | "float" | "choice" | "bool";

/** 一个可调参数的元数据。范围类字段对 choice/bool 为 null。 */
export interface ParamMeta {
  key: string;
  label: string;
  type: ParamType;
  default: number | string | boolean;
  min: number | null;
  max: number | null;
  step: number | null;
  choices: string[] | null;
}

/** 一种已注册算法。 */
export interface AlgorithmMeta {
  key: string;
  name: string;
  category: "classic" | "deep";
  description: string;
  /** 无参数时为空数组（字段存在，不省略） */
  params: ParamMeta[];
}

export interface AlgorithmList {
  algorithms: AlgorithmMeta[];
}

interface RawParamMeta {
  key?: string;
  name?: string;
  label?: string;
  type: ParamType;
  default: number | string | boolean;
  min?: number | null;
  max?: number | null;
  minimum?: number | null;
  maximum?: number | null;
  step?: number | null;
  choices?: string[] | null;
}

interface RawAlgorithmMeta {
  key: string;
  name: string;
  category: "classic" | "deep";
  description: string;
  params: RawParamMeta[];
}

const PARAM_LABELS: Record<string, string> = {
  n_estimators: "树数量",
  max_depth: "最大深度",
  learning_rate: "学习率",
  C: "正则强度 C",
  alpha: "平滑系数",
  epochs: "训练轮数",
  hidden: "隐藏层宽度",
};

/** 模型指标；训练未完成时为 null。 */
export interface ModelMetrics {
  auc: number | null;
  f1: number | null;
  precision: number | null;
  mcc: number | null;
  recall_at_20pct_loc: number | null;
  popt: number | null;
}

/** 一轮训练记录；经典模型没有轮次概念，其模型下为空数组。 */
export interface EpochPoint {
  epoch: number;
  loss: number | null;
  val_auc: number | null;
}

export type TrainingStatus = "QUEUED" | "RUNNING" | "DONE" | "FAILED";
export type ModelTrainingStatus = "PENDING" | "RUNNING" | "DONE" | "FAILED";

/** 批次中单个模型的状态与结果。 */
export interface TrainingModelState {
  model_run_id: number | null;
  key: string;
  name: string;
  status: ModelTrainingStatus;
  error: string | null;
  metrics: ModelMetrics | null;
  history: EpochPoint[];
  is_active: boolean;
}

export interface TrainingConfig {
  feature_set: FeatureSet;
  models: string[];
  train_ratio: number;
  missing_strategy?: "drop" | "zero" | "median" | "mean";
  scaling?: "minmax" | "standardize";
  feature_selection?: "none" | "variance";
  feature_keep?: number;
  imputed_cells?: number;
  selected_features?: string[];
  hyperparams: Record<string, Record<string, number | string | boolean>>;
  /** 用上传数据集标注时的数据集标识；缺省表示用仓库 SZZ 标签 */
  dataset_id?: number | null;
  /** 上传数据集中能与本仓库特征匹配、实际参与训练的样本数 */
  uploaded_matched?: number;
  /** 训练数据来源：仓库 SZZ 标签 / 公开数据集自带特征 */
  data_source?: "repository" | "public_dataset";
  dataset_name?: string;
  dataset_projects?: string[];
  split_strategy?: "time" | "comparison";
}

export interface TrainingBatch {
  batch_id: string;
  repository_id: number | null;
  status: TrainingStatus;
  message: string | null;
  config: TrainingConfig;
  split: { train_samples: number; test_samples: number } | null;
  models: TrainingModelState[];
}

/** 已训练模型的完整记录（`PUT /models/{id}/activate` 的返回）。 */
export interface ModelRunRecord {
  id: number;
  name: string;
  model_type: string;
  feature_set: string;
  trained_at: string | null;
  is_active: boolean;
  auc: number | null;
  f1: number | null;
  precision: number | null;
  mcc: number | null;
  recall_at_20pct_loc: number | null;
  popt: number | null;
}

export interface TrainRequest {
  feature_set?: FeatureSet;
  models?: string[];
  train_ratio?: number;
  missing_strategy?: "drop" | "zero" | "median" | "mean";
  scaling?: "minmax" | "standardize";
  feature_selection?: "none" | "variance";
  feature_keep?: number;
  hyperparams?: Record<string, Record<string, number | string | boolean>>;
  /** 样本标签来源：上传数据集；缺省表示用 SZZ 标注（变更 wire-dataset-labels-into-training） */
  dataset_id?: number;
}

export interface DatasetTrainRequest {
  models?: string[];
  train_ratio?: number;
  projects?: string[];
  missing_strategy?: "drop" | "zero" | "median" | "mean";
  scaling?: "minmax" | "standardize";
  feature_selection?: "none" | "variance";
  feature_keep?: number;
  promote_to_global?: boolean;
  hyperparams?: Record<string, Record<string, number | string | boolean>>;
}

export interface ComparisonRequest {
  models?: string[];
  train_ratio?: number;
  hyperparams?: Record<string, Record<string, number | string | boolean>>;
}

export interface ComparisonStart {
  comparison_id: string;
  split: { train_samples: number; test_samples: number };
  common_samples: number;
  batches: { feature_set: string; batch_id: string }[];
}

export interface ComparisonStatus {
  comparison_id: string;
  batches: TrainingBatch[];
}

/** 查询算法清单及其可调参数元数据（训练页表单完全由它驱动）。 */
export async function fetchAlgorithms(): Promise<AlgorithmList> {
  const raw = await apiGet<{ algorithms: RawAlgorithmMeta[] }>("/algorithms");
  return {
    algorithms: raw.algorithms.map((algorithm) => ({
      ...algorithm,
      params: algorithm.params.map((param) => {
        const key = param.key ?? param.name ?? "";
        return {
          key,
          label: param.label ?? PARAM_LABELS[key] ?? key,
          type: param.type,
          default: param.default,
          min: param.min ?? param.minimum ?? null,
          max: param.max ?? param.maximum ?? null,
          step:
            param.step ??
            (param.type === "int" ? 1 : param.type === "float" ? 0.001 : null),
          choices: param.choices ?? null,
        };
      }),
    })),
  };
}

/** 发起一次训练；立即返回批次标识，训练在后台执行。 */
export function startTraining(
  repositoryId: number,
  payload: TrainRequest = {},
): Promise<{ batch_id: string; status: TrainingStatus }> {
  return apiPost<{ batch_id: string; status: TrainingStatus }>(
    `/repositories/${repositoryId}/train`,
    payload,
  );
}

/** 用公开数据集自带的 14 维特征训练基准模型；模型不绑定仓库。 */
export function startDatasetTraining(
  datasetId: number,
  payload: DatasetTrainRequest = {},
): Promise<{ batch_id: string; status: TrainingStatus }> {
  return apiPost<{ batch_id: string; status: TrainingStatus }>(
    `/datasets/${datasetId}/train`,
    payload,
  );
}

/** 查询批次进度、切分结果、各模型指标与逐轮记录。 */
export function fetchTrainingBatch(batchId: string): Promise<TrainingBatch> {
  return apiGet<TrainingBatch>(`/training-batches/${encodeURIComponent(batchId)}`);
}

/** 发起两类特征集对比训练；同一批提交、同一时间切分、同一模型集合。 */
export function startTrainingComparison(
  repositoryId: number,
  payload: ComparisonRequest = {},
): Promise<ComparisonStart> {
  return apiPost<ComparisonStart>(
    `/repositories/${repositoryId}/train-comparison`,
    payload,
  );
}

/** 查询两类特征集对比训练的两侧批次。 */
export function fetchTrainingComparison(
  comparisonId: string,
): Promise<ComparisonStatus> {
  return apiGet<ComparisonStatus>(
    `/training-comparisons/${encodeURIComponent(comparisonId)}`,
  );
}

/** 把某个已训练模型设为生效；同一时刻只有一个生效模型。 */
export function activateModel(modelRunId: number): Promise<ModelRunRecord> {
  return apiPut<ModelRunRecord>(`/models/${modelRunId}/activate`, {});
}
