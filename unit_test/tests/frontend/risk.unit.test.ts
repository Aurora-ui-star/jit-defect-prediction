// === AI 辅助说明 ===
// 本文件共 19 条测试用例
// [AI生成]：0 条
// [AI生成-人工修改]：18 条
// [手写]：1 条
// 使用工具：DeepSeek Harness（deepseek-v3.2）
// 提示词见：prompts/unit_frontend_risk_09.md
/**
 * 风险结论工具的纯函数单元测试（Node 环境，无 DOM、无网络）。
 *
 * 判定口径必须与后端 `classify_risk` 完全一致：≥ 阈值判为有缺陷，边界归入命中一侧。
 */
import { describe, expect, it } from "vitest";

import {
  DEFECT_THRESHOLD,
  RISK_LABELS,
  SUSPICION_LABELS,
  parseRiskLevel,
  riskLevelOf,
} from "../../../frontend/src/utils/risk";

describe("riskLevelOf —— 概率转结论", () => {
  // 来源：[手写]
  it("默认阈值是 0.5，与后端 DEFAULT_THRESHOLD 对齐", () => {
    expect(DEFECT_THRESHOLD).toBe(0.5);
  });

  // 来源：[AI生成-人工修改]
  it.each([
    [0.92, "HIGH"],
    [0.1, "LOW"],
    [0.5, "HIGH"],
    [0.4999, "LOW"],
    [0, "LOW"],
    [1, "HIGH"],
  ])("概率 %s 判为 %s", (probability, expected) => {
    // Arrange / Act
    const result = riskLevelOf(probability);
    // Assert（已复核）
    expect(result).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it.each([
    [0.55, 0.6, "LOW"],
    [0.6, 0.6, "HIGH"],
    [0.69, 0.6, "HIGH"],
    [0.95, 0.99, "LOW"],
  ])("自定义阈值 %s/%s 判为 %s", (probability, threshold, expected) => {
    expect(riskLevelOf(probability, threshold)).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it("永远不会返回 MEDIUM（提交级只有两档）", () => {
    const levels = [0, 0.3, 0.5, 0.7, 1].map((value) => riskLevelOf(value));
    expect(new Set(levels)).toEqual(new Set(["HIGH", "LOW"]));
  });
});

describe("parseRiskLevel —— 筛选值解析", () => {
  // 来源：[AI生成-人工修改]
  it.each([
    ["HIGH", "HIGH"],
    ["LOW", "LOW"],
    ["MEDIUM", null],
    ["", null],
    ["unknown", null],
  ])("筛选值 %s 解析为 %s", (value, expected) => {
    // Arrange / Act
    const result = parseRiskLevel(value);
    // Assert（已复核）
    expect(result).toBe(expected);
  });
});

describe("文案映射", () => {
  // 来源：[AI生成-人工修改]
  it("提交级结论使用「有缺陷 / 无缺陷」", () => {
    expect(RISK_LABELS.HIGH).toBe("有缺陷");
    expect(RISK_LABELS.LOW).toBe("无缺陷");
    expect(RISK_LABELS.MEDIUM).toBe("中可疑");
  });

  // 来源：[AI生成-人工修改]
  it("行级可疑度使用三档「可疑」表述", () => {
    expect(SUSPICION_LABELS).toEqual({ HIGH: "高可疑", MEDIUM: "中可疑", LOW: "低可疑" });
  });
});
