// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DefectRateChart } from "./TrendCharts";
import type { TrendPoint } from "../../api/types";

// ECharts 依赖 canvas，jsdom 无实现。这里只断言 option 的配置，
// 图表几何由手工走查覆盖。
const captured: { option?: Record<string, unknown> } = {};

vi.mock("echarts-for-react/lib/core", () => ({
  default: ({ option }: { option: Record<string, unknown> }) => {
    captured.option = option;
    return <div data-testid="echarts-stub" />;
  },
}));

vi.mock("./echarts", () => ({ echarts: {} }));

beforeEach(() => {
  captured.option = undefined;
});

afterEach(() => {
  cleanup();
});

/** 造一个趋势点；`defectRate` 用 0~1 的小数。 */
function point(period: string, defectRate: number): TrendPoint {
  return {
    period,
    commits: 30,
    defect_commits: Math.round(30 * defectRate),
    defect_rate: defectRate,
    high_risk_commits: 8,
  } as TrendPoint;
}

/** 取顶层 yAxis（本组件的配置里它始终是单个对象）。 */
function yAxis(): Record<string, unknown> {
  return (captured.option?.yAxis ?? {}) as Record<string, unknown>;
}

/** 取第一条 series。 */
function series(): Record<string, unknown> {
  return ((captured.option?.series ?? []) as Array<Record<string, unknown>>)[0];
}

describe("DefectRateChart —— Y 轴按数据自适应", () => {
  it("数据只有个位数百分比时，Y 轴缩到能看清的高度", () => {
    // 真实数据：jgit 的 12 个月里最高 3.45%。原先固定 max: 1（100%），
    // 折线被压在坐标轴最底部，整张图看起来像「没有数据」
    render(
      <DefectRateChart
        points={[
          point("2025-11", 0.0333),
          point("2025-12", 0),
          point("2026-01", 0),
          point("2026-02", 0.0345),
        ]}
      />,
    );

    const max = yAxis().max as number;
    expect(max).toBeLessThanOrEqual(0.1);
    expect(max).toBeGreaterThan(0.0345);
  });

  it("全为 0 时仍留出刻度，不退化成贴底直线", () => {
    render(<DefectRateChart points={[point("2026-01", 0), point("2026-02", 0)]} />);

    // 没有下限的话 max 会是 0，坐标轴没有可读刻度
    expect(yAxis().max).toBe(0.05);
  });

  it("真出现高比例时不超过 100%，折线不会被顶出画布", () => {
    render(<DefectRateChart points={[point("2026-01", 1), point("2026-02", 0.8)]} />);

    expect(yAxis().max).toBe(1);
  });

  it("峰值点留出顶部余量，圆点不会被顶边线切掉", () => {
    render(<DefectRateChart points={[point("2026-01", 0.5)]} />);

    // 余量 15%：0.5 * 1.15 = 0.575，必须严格大于峰值
    expect(yAxis().max as number).toBeGreaterThan(0.5);
  });
});

describe("DefectRateChart —— 离散数据不做平滑", () => {
  it("关掉平滑：0 → 3% → 0 不能被画成连续波浪", () => {
    // 平滑会让人误以为中间月份也有非零值，实际那些月就是 0
    render(<DefectRateChart points={[point("2026-01", 0), point("2026-02", 0.03)]} />);

    expect(series().smooth).toBe(false);
  });

  it("保留数据点符号：0 值与「没有数据」在图上必须可区分", () => {
    render(<DefectRateChart points={[point("2026-01", 0), point("2026-02", 0.03)]} />);

    expect(series().showSymbol).toBe(true);
  });
});
