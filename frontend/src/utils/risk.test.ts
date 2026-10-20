import { describe, expect, it } from "vitest";

import { RISK_LABELS, riskLevelOf } from "./risk";

describe("riskLevelOf", () => {
  it("按概率返回风险等级", () => {
    expect(riskLevelOf(0.92)).toBe("HIGH");
    expect(riskLevelOf(0.45)).toBe("MEDIUM");
    expect(riskLevelOf(0.09)).toBe("LOW");
  });

  it("边界值归入较高等级", () => {
    expect(riskLevelOf(0.7)).toBe("HIGH");
    expect(riskLevelOf(0.3)).toBe("MEDIUM");
    expect(riskLevelOf(0.6999)).toBe("MEDIUM");
    expect(riskLevelOf(0.2999)).toBe("LOW");
  });

  it("每个等级都有中文标签", () => {
    expect(RISK_LABELS.HIGH).toBe("高风险");
    expect(RISK_LABELS.MEDIUM).toBe("中风险");
    expect(RISK_LABELS.LOW).toBe("低风险");
  });
});
