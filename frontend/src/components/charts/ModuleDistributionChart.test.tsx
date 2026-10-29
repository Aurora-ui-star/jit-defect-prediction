// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ModuleDistributionChart } from "./ModuleDistributionChart";
import { RISK_COLOR } from "../../theme/tokens";

// ECharts 依赖 canvas，jsdom 无实现。这里只验证 option 的数据映射与空态，
// 不渲染真实图表；图表几何由手工走查覆盖。
const captured: { option?: Record<string, unknown> } = {};

vi.mock("echarts-for-react/lib/core", () => ({
  // 替身必须把 style 落到 DOM 上：探测容器高度的用例依赖它。
  // ReactEChartsCore 实际也把 style 应用在容器 div 上。
  default: ({
    option,
    style,
  }: {
    option: Record<string, unknown>;
    style?: Record<string, string>;
  }) => {
    captured.option = option;
    return <div data-testid="echarts-stub" style={style} />;
  },
}));

vi.mock("./echarts", () => ({ echarts: {} }));

afterEach(() => {
  cleanup();
  captured.option = undefined;
});

const MODULES = [
  { module: "core", commits: 6, high_risk_commits: 4, high_risk_share: 4 / 6 },
  { module: "web", commits: 3, high_risk_commits: 1, high_risk_share: 1 / 3 },
  { module: "docs", commits: 1, high_risk_commits: 0, high_risk_share: 0 },
];

describe("ModuleDistributionChart", () => {
  it("类目轴最上方是提交数最多的模块", () => {
    render(<ModuleDistributionChart modules={MODULES} />);
    const yAxis = captured.option?.yAxis as { data: string[] };

    // ECharts 类目轴自下而上，数组末项显示在最上方
    expect(yAxis.data).toEqual(["docs", "web", "core"]);
  });

  it("条长取提交数，颜色按该模块的高风险占比", () => {
    render(<ModuleDistributionChart modules={MODULES} />);
    const series = (captured.option?.series as Array<{ data: unknown[] }>)[0];

    expect(series.data).toEqual([
      expect.objectContaining({ value: 1 }),
      expect.objectContaining({ value: 3 }),
      expect.objectContaining({ value: 6 }),
    ]);
    // core 占比 4/6 ≈ 67% → HIGH；web 33% → MEDIUM；docs 0 → LOW
    const colors = series.data.map(
      (item) => (item as { itemStyle: { color: string } }).itemStyle.color,
    );
    expect(colors).toEqual([RISK_COLOR.LOW, RISK_COLOR.MEDIUM, RISK_COLOR.HIGH]);
  });

  it("高度随模块数增长，且被限制在上下限之间", () => {
    const heightOf = () => screen.getByTestId("echarts-stub").style.height;

    // 用 5 个模块：3 个模块算出来 178px 已落到 200px 下限，体现不出增长
    render(
      <ModuleDistributionChart
        modules={Array.from({ length: 5 }, (_, i) => ({
          module: `m${i}`,
          commits: 1,
          high_risk_commits: 0,
          high_risk_share: 0,
        }))}
      />,
    );
    const five = heightOf();
    cleanup();

    render(<ModuleDistributionChart modules={[MODULES[0]]} />);
    const one = heightOf();
    cleanup();

    render(
      <ModuleDistributionChart
        modules={Array.from({ length: 40 }, (_, i) => ({
          module: `m${i}`,
          commits: 1,
          high_risk_commits: 0,
          high_risk_share: 0,
        }))}
      />,
    );
    const many = heightOf();

    // 1 个模块有 200px 下限，40 个模块有 520px 上限
    expect(one).toBe("200px");   // 下限
    expect(many).toBe("520px");  // 上限
    expect(parseInt(five, 10)).toBeGreaterThan(200);
  });
});
