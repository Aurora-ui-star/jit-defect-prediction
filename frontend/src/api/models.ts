/**
 * API-06：查询模型评估结果。契约见《产品设计文档》2.8。
 *
 * 前端此前从未调用过该接口，导致风险列表只能显示「当前生效版本 #1」——
 * 用户看不出是哪个算法打的分。本文件补齐这一环。
 */

import { apiDelete, apiGet, apiPost } from "./client";
import type { ModelScope } from "./types";

/** 一条模型记录。指标可能为 null（训练失败或尚未评估），原样保留不省略。 */
export interface ModelRun {
  id: number;
  name: string;
  /** 模型键名，如 `random_forest` / `dnn` */
  model_type: string;
  feature_set: string;
  trained_at: string | null;
  auc: number | null;
  /** F1 / Precision / Recall 由后端按仓库当前风险阈值重算（C8） */
  f1: number | null;
  precision: number | null;
  /** 召回率；与 f1 / precision / mcc 一样随判定阈值变化 */
  recall: number | null;
  mcc: number | null;
  recall_at_20pct_loc: number | null;
  popt: number | null;
  /** 上面四项分类指标对应的判定阈值；null 表示历史模型未记录（按 0.50 理解） */
  threshold: number | null;
  is_active: boolean;
  /** 模型所属仓库；null 表示跨仓库模型（全局 / 数据集） */
  repository_id?: number | null;
  /** 作用域：本仓库 / 全局 / 数据集；老接口没有该字段时按本仓库处理 */
  scope?: ModelScope;
  /** 数据集模型的来源数据集（如 `upload-1a2b3c4d`）；其它作用域为 null */
  dataset_key?: string | null;
  /** 所属训练批次 id，用于识别「最近一批」 */
  batch_id?: string | null;
  /**
   * 评估完成时间；为空表示还没在评估页确认过。
   *
   * 训练只产出模型不算指标，所以指标全为 null 分两种：
   * 还没评估（这个字段为空），或评估了但样本不足算不出来。
   * 两者要分开，前者可以点「开始评估」，后者点了也没用。
   */
  evaluated_at?: string | null;
}

export interface ModelList {
  total: number;
  items: ModelRun[];
}

/** 模型键名 → 中文显示名。未收录的键名原样显示，不猜。 */
const MODEL_LABELS: Record<string, string> = {
  logistic: "逻辑回归",
  random_forest: "随机森林",
  xgboost: "XGBoost",
  naive_bayes: "朴素贝叶斯",
  dnn: "深度神经网络",
  lstm: "LSTM",
  cnn: "卷积神经网络",
  transformer: "Transformer",
};

/** 把模型键名翻成中文；未收录时回退到键名本身。 */
export function modelLabel(modelType: string): string {
  return MODEL_LABELS[modelType] ?? modelType;
}

/** 模型来源的中文口径：本仓库模型 / 跨仓库模型 / 全局模型 / 数据集模型。 */
export const MODEL_SCOPE_LABELS: Record<ModelScope, string> = {
  repo: "本仓库模型",
  cross: "跨仓库模型",
  global: "全局模型",
  dataset: "数据集模型",
};

/**
 * 模型来源说明，用于风险列表、趋势、导出等「这批数字是谁算的」场景。
 *
 * 跨仓库模型要带上源仓库，否则用户看到「跨仓库模型」也无法回去核对训练数据。
 */
export function describeModelScope(
  scope: ModelScope | undefined,
  sourceRepositoryLabel?: string | null,
): string {
  const resolved = scope ?? "repo";
  const label = MODEL_SCOPE_LABELS[resolved];
  if (resolved === "repo" || resolved === "global") return label;
  return sourceRepositoryLabel ? `${label}（${sourceRepositoryLabel}）` : label;
}

/**
 * 查询模型记录（API-06）。
 *
 * 后端当前不支持按仓库过滤，返回的是全库模型；调用方需按 id 自行匹配。
 *
 * ``metrics`` 可选：传入指标键数组时，后端只返回这些指标列（其余字段省略），
 * 用于按需拉取部分指标列的场景；不传则返回全部指标。模型管理页数据量小，
 * 默认全量拉取后在前端过滤列，不传此参数。
 */
export function fetchModels(metrics?: MetricKey[]): Promise<ModelList> {
  const path =
    metrics && metrics.length > 0
      ? `/models?metrics=${metrics.join(",")}`
      : "/models";
  return apiGet<ModelList>(path);
}

/**
 * 评估一个模型（API-06 的补充）。
 *
 * 训练只产出模型，指标要用户确认后才算；调这个接口按仓库当前缺陷阈值
 * 算出 AUC / F1 / Precision / Recall / MCC / Popt 并落库。
 * 可重复调用：调过阈值后重新评估，分类指标会跟着变。
 */
export function evaluateModel(modelRunId: number): Promise<{
  model_run_id: number;
  evaluated_at: string | null;
  threshold: number;
  samples: number;
  metrics: Record<string, number | null>;
}> {
  return apiPost(`/models/${modelRunId}/evaluate`, {});
}

/** 在模型列表中按 id 找出当前生效的那条；找不到返回 null。 */
export function findModelById(
  models: ModelRun[],
  id: number | null,
): ModelRun | null {
  if (id === null) return null;
  return models.find((model) => model.id === id) ?? null;
}

/** 删除模型记录与产物；生效模型需先切换，否则后端返回 MODEL_ACTIVE。 */
export function deleteModel(modelRunId: number): Promise<{ deleted: number }> {
  return apiDelete<{ deleted: number }>(`/models/${modelRunId}`);
}

/**
 * 可排序的指标键，与后端 `_model_payload` 的指标字段一致。
 *
 * 单独列出而不是用 `keyof ModelRun`：ModelRun 还含 id / name 等非指标字段，
 * 用整体 keyof 会让「按 name 排序」这类误用也能通过类型检查。
 */
export type MetricKey =
  | "auc"
  | "f1"
  | "precision"
  | "mcc"
  | "recall_at_20pct_loc"
  | "popt";

/** 全部指标键，顺序即展示顺序；模型管理页用其做指标勾选的默认值。 */
export const ALL_METRIC_KEYS: readonly MetricKey[] = [
  "auc",
  "f1",
  "precision",
  "mcc",
  "recall_at_20pct_loc",
  "popt",
];
