// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { STALE_AFTER_MS, formatElapsed, progressViewOf, stageLabel } from "./analysisProgress";

const NOW = Date.parse("2026-10-27T12:00:00Z");

describe("stageLabel", () => {
  it("映射后端阶段到中文", () => {
    expect(stageLabel("CLONE")).toBe("克隆中");
    expect(stageLabel("PARSE")).toBe("解析提交");
  });

  it("未知阶段不把原始枚举暴露给用户", () => {
    expect(stageLabel(null)).toBe("分析中");
    expect(stageLabel("WHATEVER")).toBe("分析中");
  });
});

describe("formatElapsed", () => {
  const MIN = 60_000;
  const HOUR = 60 * MIN;
  const DAY = 24 * HOUR;

  it("分档且只保留一个量级", () => {
    expect(formatElapsed(0)).toBe("不到 1 分钟");
    expect(formatElapsed(MIN)).toBe("1 分钟");
    expect(formatElapsed(HOUR + 5 * MIN)).toBe("1 小时");
    expect(formatElapsed(7 * DAY + 3 * HOUR)).toBe("7 天");
  });

  it("负数与非法值不产生错误文案", () => {
    expect(formatElapsed(-1)).toBe("");
    expect(formatElapsed(Number.NaN)).toBe("");
  });
});

describe("progressViewOf —— 完成 / 失败 / 排队", () => {
  it("完成态给 100%，即使老数据没有 total", () => {
    const view = progressViewOf({ status: "DONE", progress_total: null }, NOW);

    expect(view.shape).toBe("complete");
    expect(view.percent).toBe(100);
  });

  it("失败态不给百分比，并提示可重试", () => {
    const view = progressViewOf({ status: "FAILED", progress_done: 3 }, NOW);

    expect(view.shape).toBe("failed");
    expect(view.percent).toBeNull();
    expect(view.detail).toContain("重新连接");
  });

  it("排队态显示已等待时长", () => {
    const view = progressViewOf(
      { status: "QUEUED", created_at: "2026-10-19T12:00:00Z" },
      NOW,
    );

    expect(view.shape).toBe("empty");
    expect(view.percent).toBeNull();
    expect(view.detail).toBe("已等待 8 天");
  });

  it("取消态不复用排队文案，并说明已入库数据被保留", () => {
    const view = progressViewOf({ status: "CANCELED", progress_done: 42 }, NOW);

    // 落到最后一个分支会让用户看到「等待开始」，以为没停下来
    expect(view.detail).not.toBe("等待开始");
    expect(view.detail).toContain("42 条");
    expect(view.detail).toContain("同步");
    // 取消不是故障，不该用 failed 形态
    expect(view.shape).not.toBe("failed");
  });

  it("取消时一条都没入库，就不提保留条数", () => {
    const view = progressViewOf({ status: "CANCELED", progress_done: 0 }, NOW);

    expect(view.detail).not.toContain("0 条");
    expect(view.detail).toContain("重新开始");
  });
});

describe("progressViewOf —— 运行中", () => {
  it("总量已知时给确定百分比与条数", () => {
    const view = progressViewOf(
      {
        status: "RUNNING",
        stage: "PARSE",
        progress_done: 420,
        progress_total: 2000,
        progress_percent: 21,
        progress_updated_at: "2026-10-27T11:59:58Z",
      },
      NOW,
    );

    expect(view.shape).toBe("determinate");
    expect(view.percent).toBe(21);
    expect(view.detail).toBe("解析提交 21% · 420 / 2000 条");
  });

  it("克隆阶段总量未知 → 不确定形态，不能显示成 0%", () => {
    const view = progressViewOf(
      {
        status: "RUNNING",
        stage: "CLONE",
        progress_done: 0,
        progress_total: null,
        progress_percent: null,
        progress_updated_at: "2026-10-27T11:59:59Z",
      },
      NOW,
    );

    expect(view.shape).toBe("indeterminate");
    expect(view.percent).toBeNull();
    expect(view.detail).toContain("克隆中");
  });

  it("心跳停滞超过阈值 → 提示可能已停止，但保留停在的百分比", () => {
    const staleAt = new Date(NOW - STALE_AFTER_MS - 60_000).toISOString();
    const view = progressViewOf(
      {
        status: "RUNNING",
        stage: "PARSE",
        progress_done: 100,
        progress_total: 2000,
        progress_percent: 5,
        progress_updated_at: staleAt,
      },
      NOW,
    );

    expect(view.detail).toContain("可能已停止");
    expect(view.percent).toBe(5);
  });

  it("心跳在阈值内不误报停滞", () => {
    const view = progressViewOf(
      {
        status: "RUNNING",
        stage: "PARSE",
        progress_done: 100,
        progress_total: 2000,
        progress_percent: 5,
        progress_updated_at: new Date(NOW - 3_000).toISOString(),
      },
      NOW,
    );

    expect(view.detail).toBe("解析提交 5% · 100 / 2000 条");
    expect(view.detail).not.toContain("可能已停止");
  });

  it("缺心跳时不报停滞（老数据或字段缺失）", () => {
    const view = progressViewOf(
      {
        status: "RUNNING",
        stage: "PARSE",
        progress_done: 1,
        progress_total: 2,
        progress_percent: 50,
      },
      NOW,
    );

    expect(view.detail).toBe("解析提交 50% · 1 / 2 条");
  });

  it("百分比 0 是有效值，与「未知」区分开", () => {
    const view = progressViewOf(
      {
        status: "RUNNING",
        stage: "PARSE",
        progress_done: 0,
        progress_total: 2000,
        progress_percent: 0,
        progress_updated_at: "2026-10-27T11:59:59Z",
      },
      NOW,
    );

    expect(view.shape).toBe("determinate");
    expect(view.percent).toBe(0);
  });
});
