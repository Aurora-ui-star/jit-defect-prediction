import { describe, expect, it } from "vitest";

import { periodLabel, shortPeriodLabel } from "./period";

describe("periodLabel —— 筛选控件里的时间桶标签", () => {
  it("月份桶带上年份", () => {
    // 不带年份会出真问题：jgit 的提交横跨多年，
    // 列表里会同时出现 2025-05 与 2026-05，都显示「5月」就没法选了
    expect(periodLabel("2026-05")).toBe("2026 年 5 月");
    expect(periodLabel("2025-05")).toBe("2025 年 5 月");
  });

  it("周桶带上年份与周序", () => {
    expect(periodLabel("2026-W18")).toBe("2026 年第 18 周");
    expect(periodLabel("2026-W01")).toBe("2026 年第 1 周");
  });

  it("无法解析时原样返回，不显示 NaN", () => {
    expect(periodLabel("garbage")).toBe("garbage");
    expect(periodLabel("2026-xx")).toBe("2026-xx");
  });
});

describe("shortPeriodLabel —— 图表轴上的紧凑标签", () => {
  it("月份只显示月", () => {
    expect(shortPeriodLabel("2026-05")).toBe("5月");
  });

  it("周只显示周序", () => {
    expect(shortPeriodLabel("2026-W18")).toBe("W18");
  });
});
