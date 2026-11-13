import type { ModelRun } from "../api/models";
import type { FeatureSet } from "../api/samples";
import type {
  EpochPoint,
  TrainingBatch,
  TrainingModelState,
} from "../api/training";
import type { RiskLevel } from "../utils/risk";

const MODEL_METRICS: Record<
  string,
  {
    auc: number;
    f1: number;
    precision: number;
    recall: number;
    mcc: number;
    recall_at_20pct_loc: number;
    popt: number;
  }
> = {
  logistic: {
    auc: 0.771,
    f1: 0.548,
    precision: 0.532,
    recall: 0.565,
    mcc: 0.31,
    recall_at_20pct_loc: 0.34,
    popt: 0.52,
  },
  random_forest: {
    auc: 0.812,
    f1: 0.601,
    precision: 0.58,
    recall: 0.624,
    mcc: 0.421,
    recall_at_20pct_loc: 0.4,
    popt: 0.62,
  },
  xgboost: {
    auc: 0.836,
    f1: 0.622,
    precision: 0.594,
    recall: 0.653,
    mcc: 0.455,
    recall_at_20pct_loc: 0.43,
    popt: 0.66,
  },
  naive_bayes: {
    auc: 0.704,
    f1: 0.49,
    precision: 0.51,
    recall: 0.472,
    mcc: 0.22,
    recall_at_20pct_loc: 0.29,
    popt: 0.43,
  },
  dnn: {
    auc: 0.784,
    f1: 0.57,
    precision: 0.55,
    recall: 0.592,
    mcc: 0.38,
    recall_at_20pct_loc: 0.36,
    popt: 0.58,
  },
  lstm: {
    auc: 0.791,
    f1: 0.578,
    precision: 0.557,
    recall: 0.601,
    mcc: 0.39,
    recall_at_20pct_loc: 0.37,
    popt: 0.59,
  },
  cnn: {
    auc: 0.766,
    f1: 0.54,
    precision: 0.525,
    recall: 0.556,
    mcc: 0.29,
    recall_at_20pct_loc: 0.33,
    popt: 0.49,
  },
  transformer: {
    auc: 0.801,
    f1: 0.588,
    precision: 0.566,
    recall: 0.612,
    mcc: 0.405,
    recall_at_20pct_loc: 0.39,
    popt: 0.61,
  },
};

const DEEP_MODELS = new Set(["dnn", "lstm", "cnn", "transformer"]);
const MODEL_NAMES: Record<string, string> = {
  logistic: "逻辑回归",
  random_forest: "随机森林",
  xgboost: "XGBoost",
  naive_bayes: "朴素贝叶斯",
  dnn: "DNN",
  lstm: "LSTM",
  cnn: "CNN",
  transformer: "Transformer",
};

type DemoModelMetrics = (typeof MODEL_METRICS)[string];

const SEMANTIC_LIFT: DemoModelMetrics = {
  auc: 0.018,
  f1: 0.014,
  precision: 0.009,
  recall: 0.012,
  mcc: 0.016,
  recall_at_20pct_loc: 0.021,
  popt: 0.017,
};

/**
 * 由专家特征指标推导语义特征指标。
 *
 * 演示数据必须为同一算法同时提供两类特征集，否则模型管理页的
 * 「语义特征增益」无法构成模型 × 特征集对照。
 */
function shiftMetrics(
  metrics: DemoModelMetrics,
  direction: 1 | -1,
  index: number,
): DemoModelMetrics {
  // 个别算法的 precision 在加入语义特征后略降，让差值颜色同时覆盖增益与代价。
  const precisionBias = direction === 1 && index % 3 === 0 ? -0.018 : 0;
  const next = Object.fromEntries(
    Object.entries(metrics).map(([key, value]) => {
      const lift = SEMANTIC_LIFT[key as keyof DemoModelMetrics];
      const delta = direction * lift + (key === "precision" ? precisionBias : 0);
      return [key, Number(Math.min(1, Math.max(0, value + delta)).toFixed(3))];
    }),
  ) as DemoModelMetrics;
  return next;
}

const BASE_DEMO_MODELS: ModelRun[] = Object.entries(MODEL_METRICS).map(
  ([modelType, metrics], index) => ({
    id: index + 1,
    name: `${modelType}-7-${index + 1}`,
    model_type: modelType,
    feature_set: DEEP_MODELS.has(modelType)
      ? "kamei14+semantic"
      : "kamei14",
    trained_at: `2026-11-06T0${8 + Math.floor(index / 4)}:25:00`,
    ...metrics,
    // 演示数据也带 Recall 与评估阈值，和真实模型字段保持一致
    recall: Number((metrics.f1 * 1.05).toFixed(3)),
    threshold: 0.5,
    is_active: modelType === "xgboost",
  }),
);

const COUNTERPART_DEMO_MODELS: ModelRun[] = Object.entries(
  MODEL_METRICS,
).map(([modelType, metrics], index) => {
  const baseUsesSemantic = DEEP_MODELS.has(modelType);
  return {
    id: index + 9,
    name: `${modelType}-7-${index + 9}`,
    model_type: modelType,
    feature_set: baseUsesSemantic ? "kamei14" : "kamei14+semantic",
    trained_at: `2026-11-07T0${8 + Math.floor(index / 4)}:25:00`,
    ...shiftMetrics(metrics, baseUsesSemantic ? -1 : 1, index),
    recall: Number((metrics.f1 * 0.95).toFixed(3)),
    threshold: 0.5,
    is_active: false,
  };
});

/** 8 个算法 × 2 类特征集，供演示模式做同算法、同切分的对照。 */
export const DEMO_MODELS: ModelRun[] = [
  ...BASE_DEMO_MODELS,
  ...COUNTERPART_DEMO_MODELS,
];

function epochHistory(seed: number): EpochPoint[] {
  return Array.from({ length: 6 }, (_, index) => ({
    epoch: index + 1,
    loss: Number((0.72 / (index + 1) + seed * 0.01).toFixed(4)),
    val_auc: Number(Math.min(0.84, 0.58 + index * 0.04 + seed * 0.005).toFixed(4)),
  }));
}

export interface DemoTrainingInput {
  repositoryId: number;
  featureSet: FeatureSet;
  models: string[];
  trainRatio: number;
}

export function buildDemoTrainingBatch(input: DemoTrainingInput): TrainingBatch {
  const items: TrainingModelState[] = input.models.map((key, index) => {
    const metrics = MODEL_METRICS[key] ?? MODEL_METRICS.random_forest;
    const demoModel = DEMO_MODELS.find((model) => model.model_type === key);
    return {
      // 复用全局样例模型 id，激活后评估/预测页可以直接沿用同一个 id。
      model_run_id: demoModel?.id ?? 1000 + index,
      key,
      name: MODEL_NAMES[key] ?? key,
      status: "DONE",
      error: null,
      metrics: { ...metrics },
      history: DEEP_MODELS.has(key) ? epochHistory(index) : [],
      is_active: false,
    };
  });
  const best = [...items].sort(
    (left, right) => (right.metrics?.auc ?? 0) - (left.metrics?.auc ?? 0),
  )[0];
  if (best) best.is_active = true;

  const trainSamples = Math.round(300 * input.trainRatio);
  return {
    batch_id: "demo-training-batch",
    repository_id: input.repositoryId,
    status: "DONE",
    message: "演示模式：本次训练结果由前端样例数据生成，未写入后端。",
    config: {
      feature_set: input.featureSet,
      models: input.models,
      train_ratio: input.trainRatio,
      hyperparams: {},
    },
    split: {
      train_samples: trainSamples,
      test_samples: 300 - trainSamples,
    },
    models: items,
  };
}

export const DEMO_REPOSITORIES = [
  { id: 7, url: "https://github.com/psf/requests.git" },
  { id: 8, url: "https://github.com/pallets/flask.git" },
];

export interface DemoPrediction {
  commit_hash: string;
  author: string;
  probability: number;
  label: boolean;
  risk_level: RiskLevel;
  model_source: string;
}

export const DEMO_PREDICTIONS: DemoPrediction[] = [
  {
    commit_hash: "abc1234def",
    author: "Reviewer",
    probability: 0.91,
    label: true,
    risk_level: "HIGH",
    model_source: "XGBoost · requests 本仓库模型",
  },
  {
    commit_hash: "def5678abc",
    author: "Contributor",
    probability: 0.54,
    label: true,
    risk_level: "HIGH",
    model_source: "XGBoost · requests 本仓库模型",
  },
  {
    commit_hash: "9876543fed",
    author: "Maintainer",
    probability: 0.12,
    label: false,
    risk_level: "LOW",
    model_source: "XGBoost · requests 本仓库模型",
  },
];

const EVALUATION_SAMPLES = [
  { score: 0.93, label: 1 },
  { score: 0.88, label: 1 },
  { score: 0.77, label: 0 },
  { score: 0.71, label: 1 },
  { score: 0.65, label: 1 },
  { score: 0.58, label: 0 },
  { score: 0.51, label: 0 },
  { score: 0.42, label: 1 },
  { score: 0.31, label: 0 },
  { score: 0.21, label: 0 },
  { score: 0.12, label: 0 },
  { score: 0.08, label: 0 },
];

export function demoEvaluationAt(threshold: number) {
  let tp = 0;
  let tn = 0;
  let fp = 0;
  let fn = 0;
  for (const sample of EVALUATION_SAMPLES) {
    const predicted = sample.score >= threshold;
    if (predicted && sample.label) tp += 1;
    else if (predicted) fp += 1;
    else if (sample.label) fn += 1;
    else tn += 1;
  }
  const precision = tp + fp === 0 ? 0 : tp / (tp + fp);
  const recall = tp + fn === 0 ? 0 : tp / (tp + fn);
  const f1 =
    precision + recall === 0
      ? 0
      : (2 * precision * recall) / (precision + recall);
  const denominator = Math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn));
  const mcc = denominator === 0 ? 0 : (tp * tn - fp * fn) / denominator;
  return { tp, tn, fp, fn, precision, recall, f1, mcc };
}

export const DEMO_EVALUATION_BASE = {
  model_name: "XGBoost · xgboost-7-3",
  auc: 0.836,
  recall_at_20pct_loc: 0.43,
  popt: 0.66,
  samples: EVALUATION_SAMPLES.length,
};
