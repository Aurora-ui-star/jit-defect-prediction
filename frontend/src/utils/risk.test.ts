import { describe, expect, it } from "vitest";

import { DEFECT_THRESHOLD, RISK_LABELS, riskLevelOf } from "./risk";

describe("riskLevelOf", () => {
  it("按 0.5 判定：有缺陷 / 无缺陷", () => {
    expect(riskLevelOf(0.92)).toBe("HIGH");
    expect(riskLevelOf(0.45)).toBe("LOW");
    expect(riskLevelOf(0.09)).toBe("LOW");
  });

  it("边界值 0.5 算有缺陷", () => {
    expect(DEFECT_THRESHOLD).toBe(0.5);
    expect(riskLevelOf(0.5)).toBe("HIGH");
    expect(riskLevelOf(0.4999)).toBe("LOW");
  });

  it("支持仓库自定义阈值", () => {
    expect(riskLevelOf(0.55, 0.6)).toBe("LOW");
    expect(riskLevelOf(0.65, 0.6)).toBe("HIGH");
  });

  it("标签表达缺陷结论，MEDIUM 只留给行级可疑度", () => {
    expect(RISK_LABELS.HIGH).toBe("有缺陷");
    expect(RISK_LABELS.LOW).toBe("无缺陷");
    expect(RISK_LABELS.MEDIUM).toBe("中可疑");
  });
});
