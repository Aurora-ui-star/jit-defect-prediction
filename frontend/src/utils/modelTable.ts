import { modelLabel } from "../api/models";
import type { MetricKey } from "../api/models";

export interface ModelMetricColumn {
  key: MetricKey;
  label: string;
  hint: string;
  width: number;
}

/** 所有模型指标表统一使用同一组列定义与顺序。 */
export const MODEL_METRIC_COLUMNS: ModelMetricColumn[] = [
  { key: "auc", label: "AUC", hint: "整体排序能力", width: 84 },
  { key: "f1", label: "F1", hint: "精确率与召回率的调和平均", width: 72 },
  {
    key: "precision",
    label: "Precision",
    hint: "判为风险的提交中真正有缺陷的比例",
    width: 104,
  },
  { key: "mcc", label: "MCC", hint: "类别不平衡下更稳健的相关系数", width: 82 },
  {
    key: "recall_at_20pct_loc",
    label: "Recall@20%LOC",
    hint: "effort-aware：审查前 20% 代码行时的召回",
    width: 136,
  },
  {
    key: "popt",
    label: "Popt",
    hint: "effort-aware：与最优排序的差距，越接近 1 越好",
    width: 74,
  },
];

export const FEATURE_SET_LABELS: Record<string, string> = {
  kamei14: "仅专家特征",
  "kamei14+semantic": "专家 + 语义",
};

export function featureSetLabel(value: string): string {
  return FEATURE_SET_LABELS[value] ?? value;
}

export function metricText(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toFixed(3);
}

/**
 * 面向用户的模型名：算法中文名 + 短批次号。
 *
 * 后端 `name` 含内部仓库主键（如 `logistic-8-a52b59`），不能直接展示。
 */
export function modelDisplayName(model: { name: string; model_type: string }): string {
  const modelType = model.model_type || "";
  const label = modelLabel(modelType) || "模型";
  let suffix = model.name || modelType;
  // 数据集模型的命名是 dataset-<数据集标识>-<算法>-<批次>，标识本身可能含 "-"
  if (suffix.startsWith("dataset-") && modelType) {
    const marker = `-${modelType}-`;
    const index = suffix.lastIndexOf(marker);
    if (index >= 0) suffix = suffix.slice(index + marker.length);
  }
  if (modelType && suffix.startsWith(`${modelType}-`)) {
    suffix = suffix.slice(modelType.length + 1);
  }
  if (suffix.startsWith("dataset-")) {
    const batch = suffix.split("-").pop() || suffix;
    return `${label} · 基准 ${batch}`;
  }
  suffix = suffix.replace(/^\d+-/, "").replace(/-(expert|semantic)$/, "");
  if (!suffix || suffix === modelType || suffix === label) return label;
  return `${label} · ${suffix.slice(0, 8)}`;
}
