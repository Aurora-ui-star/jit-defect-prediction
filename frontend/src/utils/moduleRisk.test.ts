// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { formatShare, riskColor } from "./moduleRisk";
import { RISK_COLOR } from "../theme/tokens";

describe("formatShare", () => {
  it("整数百分比不带多余小数位", () => {
    expect(formatShare(1)).toBe("100%");
    expect(formatShare(0.5)).toBe("50%");
    expect(formatShare(0)).toBe("0%");
  });

  it("非整数保留一位小数", () => {
    expect(formatShare(1 / 3)).toBe("33.3%");
    expect(formatShare(0.1667)).toBe("16.7%");
  });

  it("非法值不产生 NaN%", () => {
    expect(formatShare(Number.NaN)).toBe("0%");
  });
});

describe("riskColor", () => {
  it("按占比分档取风险色", () => {
    expect(riskColor(0.8)).toBe(RISK_COLOR.HIGH);
    expect(riskColor(0.5)).toBe(RISK_COLOR.HIGH);
    expect(riskColor(0.3)).toBe(RISK_COLOR.MEDIUM);
    expect(riskColor(0.2)).toBe(RISK_COLOR.MEDIUM);
    expect(riskColor(0.1)).toBe(RISK_COLOR.LOW);
    expect(riskColor(0)).toBe(RISK_COLOR.LOW);
  });

  it("非法值回落到低风险色，而不是透明", () => {
    expect(riskColor(Number.NaN)).toBe(RISK_COLOR.LOW);
  });
});
