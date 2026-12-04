import { describe, expect, it } from "vitest";

import { EMPTY_MESSAGES, RISK_SORT_OPTIONS, emptyKindOf, parseRiskSort } from "./riskList";

describe("emptyKindOf", () => {
  it("有数据时返回 none", () => {
    expect(emptyKindOf({ total: 5, itemCount: 3, filterLevel: null })).toBe("none");
    expect(emptyKindOf({ total: 5, itemCount: 3, filterLevel: "HIGH" })).toBe("none");
  });

  it("总数大于 0 但当前页无数据，判为分页越界", () => {
    expect(emptyKindOf({ total: 5, itemCount: 0, filterLevel: null })).toBe("page-out-of-range");
  });

  it("总数 0 且带筛选，判为筛选结果为空", () => {
    expect(emptyKindOf({ total: 0, itemCount: 0, filterLevel: "HIGH" })).toBe("filtered-empty");
  });

  it("总数 0 且未筛选，判为尚无预测结果", () => {
    expect(emptyKindOf({ total: 0, itemCount: 0, filterLevel: null })).toBe("no-prediction");
  });

  it("边界：有数据优先于其它判定", () => {
    // total 与 itemCount 不一致时（后端异常），只要本页有数据就不展示空状态
    expect(emptyKindOf({ total: 0, itemCount: 1, filterLevel: null })).toBe("none");
  });

  it("三种空状态各有独立文案且互不相同", () => {
    const messages = Object.values(EMPTY_MESSAGES);
    expect(messages).toHaveLength(3);
    expect(new Set(messages).size).toBe(3);
    messages.forEach((message) => expect(message.length).toBeGreaterThan(0));
  });
});

describe("parseRiskSort", () => {
  it("识别审查效率排序", () => {
    expect(parseRiskSort("effort_aware")).toBe("effort_aware");
  });

  it("保留时间排序", () => {
    expect(parseRiskSort("time_desc")).toBe("time_desc");
  });

  it("非法值回落到默认排序", () => {
    expect(parseRiskSort("random")).toBe("risk_desc");
    expect(parseRiskSort("")).toBe("risk_desc");
  });

  it("下拉选项包含审查效率排序", () => {
    expect(RISK_SORT_OPTIONS.map((option) => option.value)).toContain("effort_aware");
  });
});
