// === AI 辅助说明 ===
// 本文件共 17 条测试用例
// [AI生成]：0 条
// [AI生成-人工修改]：16 条
// [手写]：1 条
// 使用工具：DeepSeek Harness（deepseek-v3.2）
// 提示词见：prompts/unit_frontend_table_10.md
/**
 * 模型表格展示工具的纯函数单元测试。
 *
 * 重点覆盖模型名的裁剪规则：后端 name 里带仓库主键与数据集标识，
 * 直接展示会暴露内部标识，必须先剥离再显示。
 */
import { describe, expect, it } from "vitest";

import {
  MODEL_METRIC_COLUMNS,
  metricText,
  modelDisplayName,
} from "../../../frontend/src/utils/modelTable";
import {
  FEATURE_SET_LABELS,
  featureSetLabel,
} from "../../../frontend/src/utils/featureSet";

describe("featureSetLabel —— 特征集中文名", () => {
  // 来源：[AI生成-人工修改]
  it.each([
    ["kamei14", "Kamei 14 维"],
    ["kamei14+semantic", "Kamei 14 维 + 代码语义"],
    ["unknown-set", "unknown-set"],
  ])("%s 显示为 %s", (value, expected) => {
    // Arrange / Act
    const result = featureSetLabel(value);
    // Assert（已复核）
    expect(result).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it("标签表覆盖三类受支持的特征集", () => {
    expect(Object.keys(FEATURE_SET_LABELS)).toEqual([
      "kamei14",
      "semantic",
      "kamei14+semantic",
    ]);
  });
});

describe("metricText —— 指标格式化", () => {
  // 来源：[手写]
  it("null 与 undefined 显示为破折号", () => {
    expect(metricText(null)).toBe("—");
    expect(metricText(undefined)).toBe("—");
  });

  // 来源：[AI生成-人工修改]
  it.each([
    [0.12345, "0.123"],
    [1, "1.000"],
    [0.5, "0.500"],
  ])("%s 保留三位小数", (value, expected) => {
    expect(metricText(value)).toBe(expected);
  });
});

describe("MODEL_METRIC_COLUMNS —— 列定义", () => {
  // 来源：[AI生成-人工修改]
  it("六项指标顺序固定，列宽为正数", () => {
    expect(MODEL_METRIC_COLUMNS.map((column) => column.key)).toEqual([
      "auc",
      "f1",
      "precision",
      "mcc",
      "recall_at_20pct_loc",
      "popt",
    ]);
    expect(MODEL_METRIC_COLUMNS.every((column) => column.width > 0)).toBe(true);
  });
});

describe("modelDisplayName —— 面向用户的模型名", () => {
  // 来源：[AI生成-人工修改]
  it.each([
    [{ name: "logistic-8-a52b59", model_type: "logistic" }, "逻辑回归 · a52b59"],
    [{ name: "xgboost-2-1234567890", model_type: "xgboost" }, "XGBoost · 12345678"],
    [
      { name: "dataset-upload-3068dcd4d9ec-logistic-09e517", model_type: "logistic" },
      "逻辑回归 · 09e517",
    ],
    [{ name: "logistic-1-expert", model_type: "logistic" }, "逻辑回归 · expert"],
    [{ name: "logistic-1-prod-expert", model_type: "logistic" }, "逻辑回归 · prod"],
    [{ name: "", model_type: "dnn" }, "深度神经网络"],
    [{ name: "svm-1-abcd", model_type: "svm" }, "svm · abcd"],
  ])("%o 显示为 %s", (model, expected) => {
    // Arrange / Act
    const result = modelDisplayName(model);
    // Assert（已复核）
    expect(result).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it("未知算法类型回退到类型名本身，不抛异常", () => {
    expect(modelDisplayName({ name: "mystery-model-1", model_type: "mystery" })).toContain(
      "mystery",
    );
  });
});
