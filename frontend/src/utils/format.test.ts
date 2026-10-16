import { describe, expect, it } from "vitest";

import {
  UNKNOWN_TEXT,
  formatAuthor,
  formatDateTime,
  formatProbability,
  totalPages,
} from "./format";

describe("formatDateTime", () => {
  it("把 ISO 8601 时间格式化为 YYYY-MM-DD HH:mm", () => {
    expect(formatDateTime("2026-09-18T10:24:00+08:00")).toBe("2026-09-18 10:24");
  });

  it("统一按东八区展示，不受输入时区影响", () => {
    // UTC 02:24 与东八区 10:24 是同一时刻，应得到相同展示
    expect(formatDateTime("2026-09-18T02:24:00Z")).toBe(formatDateTime("2026-09-18T10:24:00+08:00"));
  });

  it("跨日边界：UTC 晚间时间落到东八区次日", () => {
    expect(formatDateTime("2026-09-17T20:00:00Z")).toBe("2026-09-18 04:00");
  });

  it("无法解析的输入返回占位符而不是抛错", () => {
    expect(formatDateTime("not-a-date")).toBe(UNKNOWN_TEXT);
  });

  it("空值返回占位符", () => {
    expect(formatDateTime("")).toBe(UNKNOWN_TEXT);
    expect(formatDateTime(null)).toBe(UNKNOWN_TEXT);
    expect(formatDateTime(undefined)).toBe(UNKNOWN_TEXT);
  });
});

describe("formatProbability", () => {
  it("把 0~1 的概率格式化为保留一位小数的百分数", () => {
    expect(formatProbability(0.92)).toBe("92.0%");
    expect(formatProbability(0.4567)).toBe("45.7%");
  });

  it("边界值 0 与 1", () => {
    expect(formatProbability(0)).toBe("0.0%");
    expect(formatProbability(1)).toBe("100.0%");
  });

  it("非有限值返回占位符", () => {
    expect(formatProbability(Number.NaN)).toBe(UNKNOWN_TEXT);
    expect(formatProbability(Number.POSITIVE_INFINITY)).toBe(UNKNOWN_TEXT);
  });

  it("空值返回占位符", () => {
    expect(formatProbability(null)).toBe(UNKNOWN_TEXT);
    expect(formatProbability(undefined)).toBe(UNKNOWN_TEXT);
  });
});

describe("formatAuthor", () => {
  it("正常作者名原样返回", () => {
    expect(formatAuthor("zhangsan")).toBe("zhangsan");
  });

  it("空串与纯空白返回占位符", () => {
    expect(formatAuthor("")).toBe(UNKNOWN_TEXT);
    expect(formatAuthor("   ")).toBe(UNKNOWN_TEXT);
  });

  it("空值返回占位符", () => {
    expect(formatAuthor(null)).toBe(UNKNOWN_TEXT);
    expect(formatAuthor(undefined)).toBe(UNKNOWN_TEXT);
  });
});

describe("totalPages", () => {
  it("整除与不整除都向上取整", () => {
    expect(totalPages(2000, 20)).toBe(100);
    expect(totalPages(2001, 20)).toBe(101);
    expect(totalPages(21, 20)).toBe(2);
  });

  it("边界：0 条返回 0 页，1 条返回 1 页", () => {
    expect(totalPages(0, 20)).toBe(0);
    expect(totalPages(1, 20)).toBe(1);
  });

  it("每页条数非法时返回 0 页，不产生 Infinity 或 NaN", () => {
    expect(totalPages(100, 0)).toBe(0);
    expect(totalPages(100, -1)).toBe(0);
  });

  it("总数非法时返回 0 页", () => {
    expect(totalPages(-1, 20)).toBe(0);
    expect(totalPages(Number.NaN, 20)).toBe(0);
  });
});
