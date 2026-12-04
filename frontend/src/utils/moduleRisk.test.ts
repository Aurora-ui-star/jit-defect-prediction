// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { formatShare } from "./moduleRisk";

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
