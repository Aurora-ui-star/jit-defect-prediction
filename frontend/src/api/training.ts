/**
 * 训练页的接口封装（变更 `add-training-console`）。
 *
 * 契约唯一依据：`openspec/changes/add-training-console/design.md`「接口契约」节。
 * 要改字段先改规格，不要先改这里。
 */

import { apiGet, apiPost } from "./client";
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

/** 训练集自查指标；训练完成时计算，不代表测试集效果。 */
export interface TrainMetrics {
  samples: number;
  threshold: number;
  auc: number;
  f1: number;
  precision: number;
  recall: number;
  mcc: number;
  recall_at_20pct_loc: number;
  popt: number;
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
  /**
   * 指标；**未评估时为 null**。
   *
   * 训练只产出模型，不算指标。要看指标得去评估页点「开始评估」：
   * 这样页面上每个数字都是用户确认过的，也知道是按哪条阈值算的。
   */
  metrics: ModelMetrics | null;
  /** 是否已在评估页确认过（与 `metrics === null` 同义，单独给出便于渲染） */
  evaluated?: boolean;
  evaluated_at?: string | null;
  /** 训练集自查指标；训练未完成或旧批次没有该字段时为 null */
  train_metrics?: TrainMetrics | null;
  history: EpochPoint[];
  is_active: boolean;
}

export interface TrainingConfig {
  feature_set: FeatureSet;
  models: string[];
  train_ratio: number;
  hyperparams: Record<string, Record<string, number | string | boolean>>;
  /** 公开数据集训练时的数据集标识；仓库训练没有该字段 */
  dataset_id?: number | null;
  /** 公开数据集训练时的数据集标识（`dataset_key`，便于展示来源） */
  dataset_key?: string;
  /** 训练来源：`dataset` 表示公开数据集独立训练 */
  scope?: string;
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
  hyperparams?: Record<string, Record<string, number | string | boolean>>;
}

/** 公开数据集训练请求：用数据集自带的 14 维特征与标签训练经典模型。 */
export interface DatasetTrainRequest {
  dataset_id: number;
  models?: string[];
  train_ratio?: number;
  /** 深度模型轮数；不传使用后端的小一档默认值 10 */
  epochs?: number;
  /** 深度模型学习率；默认 0.005 */
  learning_rate?: number;
  /** 深度模型隐层宽度；默认 32 */
  hidden?: number;
}

/** 公开数据集训练已启动的返回。 */
export interface DatasetTrainStart {
  batch_id: string;
  dataset_id: number;
  dataset_name: string;
  status: TrainingStatus;
  models: string[];
  split: { train_samples: number; test_samples: number };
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

/** 用公开数据集自带的特征训练模型；产物登记为跨仓库模型，不自动生效。 */
export function trainDatasetModel(payload: DatasetTrainRequest): Promise<DatasetTrainStart> {
  return apiPost<DatasetTrainStart>("/models/dataset", payload);
}

export interface GlobalTrainRequest {
  feature_set?: string;
  models?: string[];
  train_ratio?: number;
  epochs?: number;
  learning_rate?: number;
  hidden?: number;
  /**
   * 参与训练的仓库；不传表示使用全部仓库的已标注样本。
   */
  repository_ids?: number[];
  /** 各算法的超参覆盖，形状与仓库训练一致。 */
  hyperparams?: Record<string, Record<string, number | string | boolean>>;
}

export interface GlobalTrainResult {
  id: number;
  name: string;
  model_type: string;
  feature_set: string;
  trained_at: string | null;
  auc: number | null;
  f1: number | null;
  precision: number | null;
  mcc: number | null;
  recall_at_20pct_loc: number | null;
  popt: number | null;
  is_active: boolean;
  batch_id: string | null;
  repository_id: null;
}

/** 用所有仓库的已标注样本训练全局兜底模型；同步执行，样本有上限。 */
export function trainGlobalModel(
  payload: GlobalTrainRequest = {},
): Promise<GlobalTrainResult> {
  return apiPost<GlobalTrainResult>("/models/global", payload);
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

