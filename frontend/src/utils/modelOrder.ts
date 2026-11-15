import type { ModelRun } from "../api/models";

/** 模型展示顺序：与训练页算法卡片一致，经典模型在前、深度模型在后。 */
export const MODEL_ORDER = [
  "logistic",
  "random_forest",
  "xgboost",
  "naive_bayes",
  "dnn",
  "lstm",
  "cnn",
  "transformer",
] as const;

export const CLASSIC_MODEL_TYPES = new Set<string>(MODEL_ORDER.slice(0, 4));

export function modelOrderIndex(modelType: string): number {
  const index = MODEL_ORDER.indexOf(modelType as (typeof MODEL_ORDER)[number]);
  return index === -1 ? MODEL_ORDER.length : index;
}

export function featureSetOrder(value: string): number {
  return value === "kamei14" ? 0 : value === "kamei14+semantic" ? 1 : 2;
}

/**
 * 模型表的稳定默认顺序。
 *
 * 模型名包含训练批次后缀，直接按名称排序会出现 LSTM、logistic、DNN 这种字母序；
 * 这里先按仓库、算法定义顺序和特征集排列，最后才用名称/id 兜底。
 */
export function compareModelsByDefault(left: ModelRun, right: ModelRun): number {
  const leftRepository = left.repository_id ?? Number.MAX_SAFE_INTEGER;
  const rightRepository = right.repository_id ?? Number.MAX_SAFE_INTEGER;
  if (leftRepository !== rightRepository) return leftRepository - rightRepository;

  const algorithm =
    modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type);
  if (algorithm !== 0) return algorithm;

  const featureSet =
    featureSetOrder(left.feature_set) - featureSetOrder(right.feature_set);
  if (featureSet !== 0) return featureSet;

  return left.name.localeCompare(right.name) || left.id - right.id;
}
