import { describe, expect, it } from "vitest";

import { FEATURE_META, MISSING_TEXT, formatFeatureValue, toFeatureRows } from "./features";

describe("FEATURE_META", () => {
  it("恰好 14 项，对应 Kamei 14 维", () => {
    expect(FEATURE_META).toHaveLength(14);
  });

  it("序号与后端字段名一致（f1_ns … f14_nuc）", () => {
    const expected = [
      "f1_ns",
      "f2_nd",
      "f3_nf",
      "f4_entropy",
      "f5_la",
      "f6_ld",
      "f7_lt",
      "f8_fix",
      "f9_ndev",
      "f10_age",
      "f11_sexp",
      "f12_rexp",
      "f13_exp",
      "f14_nuc",
    ];
    expect(FEATURE_META.map((m) => m.key)).toEqual(expected);
  });

  it("字段名不重复，短名与名称都不为空", () => {
    expect(new Set(FEATURE_META.map((m) => m.key)).size).toBe(14);
    FEATURE_META.forEach((m) => {
      expect(m.short.length).toBeGreaterThan(0);
      expect(m.name.length).toBeGreaterThan(0);
    });
  });
});

describe("formatFeatureValue", () => {
  it("计数值按整数渲染", () => {
    expect(formatFeatureValue(3, "count")).toBe("3");
    expect(formatFeatureValue(0, "count")).toBe("0");
    expect(formatFeatureValue(46, "count")).toBe("46");
  });

  it("布尔值渲染为是/否，并兼容 1/0 与字符串", () => {
    expect(formatFeatureValue(true, "bool")).toBe("是");
    expect(formatFeatureValue(false, "bool")).toBe("否");
    expect(formatFeatureValue(1, "bool")).toBe("是");
    expect(formatFeatureValue(0, "bool")).toBe("否");
    expect(formatFeatureValue("true", "bool")).toBe("是");
    expect(formatFeatureValue("false", "bool")).toBe("否");
  });

  it("布尔值无法判定时给占位符", () => {
    expect(formatFeatureValue("maybe", "bool")).toBe(MISSING_TEXT);
    expect(formatFeatureValue(2, "bool")).toBe(MISSING_TEXT);
  });

  it("熵值保留至多 3 位小数并去掉尾随零", () => {
    expect(formatFeatureValue(0.77, "float")).toBe("0.77");
    expect(formatFeatureValue(0.7708, "float")).toBe("0.771");
    expect(formatFeatureValue(2.5, "float")).toBe("2.5");
  });

  it("极小非零值用区间表达，不显示成 0", () => {
    expect(formatFeatureValue(0.0001, "float")).toBe("<0.001");
    expect(formatFeatureValue(0, "float")).toBe("0");
  });

  it("年龄保留 1 位小数", () => {
    expect(formatFeatureValue(3.56, "days")).toBe("3.6");
    expect(formatFeatureValue(3.44, "days")).toBe("3.4");
    expect(formatFeatureValue(12, "days")).toBe("12");
  });

  it("缺失值统一给占位符", () => {
    expect(formatFeatureValue(null, "count")).toBe(MISSING_TEXT);
    expect(formatFeatureValue(undefined, "float")).toBe(MISSING_TEXT);
    expect(formatFeatureValue("", "count")).toBe(MISSING_TEXT);
  });

  it("非数字的异常取值原样回显，不静默吞掉", () => {
    expect(formatFeatureValue("n/a", "count")).toBe("n/a");
    expect(formatFeatureValue(Number.NaN, "count")).toBe("NaN");
  });
});

describe("toFeatureRows", () => {
  it("始终产出 14 行，与后端返回的键数无关", () => {
    // 模拟设计文档响应示例：只返回 3 个特征
    const rows = toFeatureRows({ f3_nf: 3, f6_ld: 46, f4_entropy: 0.77 });
    expect(rows).toHaveLength(14);
  });

  it("已返回的特征按标准顺序填充正确取值", () => {
    const rows = toFeatureRows({ f3_nf: 3, f6_ld: 46, f4_entropy: 0.77 });
    const byKey = Object.fromEntries(rows.map((r) => [r.meta.key, r.text]));
    expect(byKey.f3_nf).toBe("3");
    expect(byKey.f6_ld).toBe("46");
    expect(byKey.f4_entropy).toBe("0.77");
  });

  it("未返回的特征填占位符，不跳行", () => {
    const rows = toFeatureRows({ f3_nf: 3 });
    const byKey = Object.fromEntries(rows.map((r) => [r.meta.key, r.text]));
    expect(byKey.f1_ns).toBe(MISSING_TEXT);
    expect(byKey.f14_nuc).toBe(MISSING_TEXT);
    expect(rows.map((r) => r.meta.key)).toEqual(FEATURE_META.map((m) => m.key));
  });

  it("入参为空或缺失时也产出 14 行占位符", () => {
    expect(toFeatureRows(null)).toHaveLength(14);
    expect(toFeatureRows(undefined)).toHaveLength(14);
    expect(toFeatureRows({})).toHaveLength(14);
    toFeatureRows({}).forEach((row) => expect(row.text).toBe(MISSING_TEXT));
  });

  it("兼容公开数据集样本的短名特征键", () => {
    const rows = toFeatureRows({ NS: 2, ND: 3, Entropy: 0.494, LA: 12.5 });
    const byKey = Object.fromEntries(rows.map((r) => [r.meta.key, r.text]));
    expect(byKey.f1_ns).toBe("2");
    expect(byKey.f2_nd).toBe("3");
    expect(byKey.f4_entropy).toBe("0.494");
    expect(byKey.f5_la).toBe("12.5");
  });
});
