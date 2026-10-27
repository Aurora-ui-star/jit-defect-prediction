// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { elapsedLabel, formatElapsed, progressKindOf } from "./analysisProgress";

describe("progressKindOf", () => {
  it("运行中是不确定进度", () => {
    expect(progressKindOf("RUNNING")).toBe("indeterminate");
  });

  it("已完成是满条", () => {
    expect(progressKindOf("DONE")).toBe("complete");
  });

  it("失败是中断条", () => {
    expect(progressKindOf("FAILED")).toBe("failed");
  });

  it("排队中与未知状态都是空条", () => {
    expect(progressKindOf("QUEUED")).toBe("idle");
    expect(progressKindOf("WHAT")).toBe("idle");
  });
});

describe("formatElapsed", () => {
  const MIN = 60_000;
  const HOUR = 60 * MIN;
  const DAY = 24 * HOUR;

  it("不足一分钟", () => {
    expect(formatElapsed(0)).toBe("不到 1 分钟");
    expect(formatElapsed(MIN - 1)).toBe("不到 1 分钟");
  });

  it("分钟级向下取整", () => {
    expect(formatElapsed(MIN)).toBe("1 分钟");
    expect(formatElapsed(59 * MIN)).toBe("59 分钟");
  });

  it("小时级", () => {
    expect(formatElapsed(HOUR)).toBe("1 小时");
    expect(formatElapsed(23 * HOUR)).toBe("23 小时");
  });

  it("天级", () => {
    expect(formatElapsed(DAY)).toBe("1 天");
    expect(formatElapsed(7 * DAY + 3 * HOUR)).toBe("7 天");
  });

  it("负数与非法值返回空串，不产生「-1 分钟」", () => {
    expect(formatElapsed(-1)).toBe("");
    expect(formatElapsed(Number.NaN)).toBe("");
  });
});

describe("elapsedLabel", () => {
  const now = Date.parse("2026-10-27T12:00:00Z");
  const eightDaysAgo = "2026-10-19T12:00:00Z";

  it("排队中用「已等待」", () => {
    expect(elapsedLabel("QUEUED", eightDaysAgo, now)).toBe("已等待 8 天");
  });

  it("运行中用「已运行」", () => {
    expect(elapsedLabel("RUNNING", "2026-10-27T11:30:00Z", now)).toBe("已运行 30 分钟");
  });

  it("已完成 / 失败不显示时长（完成时间由「最近同步」列表达）", () => {
    expect(elapsedLabel("DONE", eightDaysAgo, now)).toBe("");
    expect(elapsedLabel("FAILED", eightDaysAgo, now)).toBe("");
  });

  it("缺失或非法时间不报错", () => {
    expect(elapsedLabel("QUEUED", null, now)).toBe("");
    expect(elapsedLabel("QUEUED", "not-a-date", now)).toBe("");
  });
});
