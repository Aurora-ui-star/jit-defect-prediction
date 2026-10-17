import { describe, expect, it } from "vitest";

import type { RiskFactor } from "../api/types";
import { formatContribution, toContributionBars } from "./reasons";

/** 造一个风险因素。 */
function factor(overrides: Partial<RiskFactor> = {}): RiskFactor {
  return {
    feature: "NF 修改文件数",
    value: 3,
    contribution: 0.82,
    description: "修改文件数偏多，缺陷引入可能性上升",
    ...overrides,
  };
}

describe("toContributionBars", () => {
  it("按贡献度绝对值降序排列", () => {
    const bars = toContributionBars([
      factor({ feature: "A", contribution: 0.2 }),
      factor({ feature: "B", contribution: 0.9 }),
      factor({ feature: "C", contribution: 0.5 }),
    ]);
    expect(bars.map((b) => b.feature)).toEqual(["B", "C", "A"]);
  });

  it("以最大绝对值为基准归一化，最大项为 1", () => {
    const bars = toContributionBars([
      factor({ feature: "A", contribution: 0.5 }),
      factor({ feature: "B", contribution: 1 }),
    ]);
    expect(bars[0].ratio).toBe(1);
    expect(bars[1].ratio).toBe(0.5);
  });

  it("负贡献也参与排序与归一化，并标记方向", () => {
    const bars = toContributionBars([
      factor({ feature: "推高", contribution: 0.4 }),
      factor({ feature: "降低", contribution: -0.8 }),
    ]);
    // -0.8 的绝对值最大，排在最前
    expect(bars[0].feature).toBe("降低");
    expect(bars[0].positive).toBe(false);
    expect(bars[0].ratio).toBe(1);
    expect(bars[1].positive).toBe(true);
    expect(bars[1].ratio).toBe(0.5);
  });

  it("保留原有字段，便于渲染说明文本", () => {
    const bars = toContributionBars([factor({ value: 46, description: "改动行数多" })]);
    expect(bars[0].value).toBe(46);
    expect(bars[0].description).toBe("改动行数多");
  });

  it("全部贡献度为 0 时比例归 0，不产生 NaN", () => {
    const bars = toContributionBars([
      factor({ feature: "A", contribution: 0 }),
      factor({ feature: "B", contribution: 0 }),
    ]);
    bars.forEach((b) => {
      expect(b.ratio).toBe(0);
      expect(Number.isNaN(b.ratio)).toBe(false);
    });
  });

  it("非法贡献度归 0，不让 NaN 传染整个图", () => {
    const bars = toContributionBars([
      factor({ feature: "正常", contribution: 0.5 }),
      factor({ feature: "异常", contribution: Number.NaN }),
    ]);
    const anomaly = bars.find((b) => b.feature === "异常");
    expect(anomaly?.contribution).toBe(0);
    expect(anomaly?.ratio).toBe(0);
    expect(bars.find((b) => b.feature === "正常")?.ratio).toBe(1);
  });

  it("空输入返回空数组", () => {
    expect(toContributionBars([])).toEqual([]);
    expect(toContributionBars(null)).toEqual([]);
    expect(toContributionBars(undefined)).toEqual([]);
  });

  it("不修改传入的数组", () => {
    const input = [factor({ feature: "A", contribution: 0.1 }), factor({ feature: "B", contribution: 0.9 })];
    const snapshot = input.map((f) => f.feature);
    toContributionBars(input);
    expect(input.map((f) => f.feature)).toEqual(snapshot);
  });
});

describe("formatContribution", () => {
  it("正数带 + 号，负数带 - 号", () => {
    expect(formatContribution(0.82)).toBe("+0.82");
    expect(formatContribution(-0.5)).toBe("-0.5");
  });

  it("整数不被误裁（回归：10.000 曾被裁成 1）", () => {
    expect(formatContribution(10)).toBe("+10");
    expect(formatContribution(100)).toBe("+100");
  });

  it("零值不加符号", () => {
    expect(formatContribution(0)).toBe("0");
  });

  it("非法值给占位符", () => {
    expect(formatContribution(Number.NaN)).toBe("—");
    expect(formatContribution(Number.POSITIVE_INFINITY)).toBe("—");
  });
});
