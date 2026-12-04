// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { formatShare, RISK_BANDS, riskBandOf } from "./moduleRisk";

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

describe("riskBandOf", () => {
  it("按占比落到对应档位，边界值归上一档", () => {
    expect(riskBandOf(0).key).toBe("none");
    expect(riskBandOf(0.01).key).toBe("low");
    // 边界值属于更高的那一档，避免 10.0% 显示成「低」
    expect(riskBandOf(0.1).key).toBe("medium");
    expect(riskBandOf(0.249).key).toBe("medium");
    expect(riskBandOf(0.25).key).toBe("high");
    expect(riskBandOf(0.499).key).toBe("high");
    // 50–75% 单独一档：JIT 数据集中在高位，只用「≥50%」会让大半张图同色
    expect(riskBandOf(0.5).key).toBe("severe");
    expect(riskBandOf(0.749).key).toBe("severe");
    expect(riskBandOf(0.75).key).toBe("critical");
    expect(riskBandOf(1).key).toBe("critical");
  });

  it("非法值落最小档，不把坏数据标成极高风险", () => {
    expect(riskBandOf(Number.NaN).key).toBe("none");
    expect(riskBandOf(Number.POSITIVE_INFINITY).key).toBe("none");
    expect(riskBandOf(-0.3).key).toBe("none");
  });

  it("档位颜色互不相同，且越严重越深", () => {
    const bands = RISK_BANDS.slice(1);
    const colors = bands.map((band) => band.color);
    expect(new Set(colors).size).toBe(colors.length);

    // 用相对亮度近似明度：越深（越严重）亮度越低。
    // 若哪个档挑错了色导致顺序反了，这里会直接失败。
    const luminance = (hex: string) => {
      const value = hex.replace("#", "");
      const [r, g, b] = [0, 2, 4].map((i) => parseInt(value.slice(i, i + 2), 16) / 255);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const brightness = colors.map(luminance);
    for (let i = 1; i < brightness.length; i += 1) {
      expect(brightness[i]!).toBeLessThan(brightness[i - 1]!);
    }

    // 相邻两档的明度差要够大，否则 18px 高的条上又分不出来
    for (let i = 1; i < brightness.length; i += 1) {
      expect(brightness[i - 1]! - brightness[i]!).toBeGreaterThan(0.06);
    }
  });

  it("区间连续无空洞", () => {
    const filled = RISK_BANDS.slice(1);
    filled.forEach((band, index) => {
      const next = filled[index + 1];
      if (next) expect(band.max).toBe(next.min);
    });
  });
});
