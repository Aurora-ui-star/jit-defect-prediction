import { describe, expect, it } from "vitest";

import type { ModelRun } from "../api/models";

import { compareModelsByDefault } from "./modelOrder";

function model(
  id: number,
  modelType: string,
  featureSet: "kamei14" | "kamei14+semantic",
  name = `${modelType}-${id}`,
): ModelRun {
  return {
    id,
    name,
    model_type: modelType,
    feature_set: featureSet,
    trained_at: "2026-11-15T10:00:00",
    auc: 0.8,
    f1: 0.5,
    precision: 0.5,
    recall: 0.5,
    mcc: 0.4,
    recall_at_20pct_loc: 0.5,
    popt: 0.5,
    threshold: 0.5,
    is_active: false,
    repository_id: 8,
  };
}

describe("模型默认顺序", () => {
  it("按算法定义顺序而不是名称字母序排列", () => {
    const ordered = [
      model(1, "lstm", "kamei14"),
      model(2, "logistic", "kamei14"),
      model(3, "dnn", "kamei14"),
      model(4, "random_forest", "kamei14"),
      model(5, "cnn", "kamei14"),
      model(6, "xgboost", "kamei14"),
      model(7, "transformer", "kamei14"),
      model(8, "naive_bayes", "kamei14"),
    ].sort(compareModelsByDefault);

    expect(ordered.map((item) => item.model_type)).toEqual([
      "logistic",
      "random_forest",
      "xgboost",
      "naive_bayes",
      "dnn",
      "lstm",
      "cnn",
      "transformer",
    ]);
  });

  it("同一算法下仅专家特征排在专家+语义前面", () => {
    const ordered = [
      model(2, "logistic", "kamei14+semantic"),
      model(1, "logistic", "kamei14"),
    ].sort(compareModelsByDefault);

    expect(ordered.map((item) => item.feature_set)).toEqual([
      "kamei14",
      "kamei14+semantic",
    ]);
  });
});
