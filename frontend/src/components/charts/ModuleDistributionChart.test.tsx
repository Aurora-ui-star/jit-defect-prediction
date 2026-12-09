// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ModuleDistributionChart } from "./ModuleDistributionChart";
import { readChartTheme } from "./chartTheme";
import { RISK_BANDS } from "../../utils/moduleRisk";

/** jsdom 里读不到 CSS 变量，配色会落到组件内置的兜底值，正好拿来断言 */
const FALLBACK_THEME = readChartTheme();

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

  it("灰条是提交总数，上层的红段按占比分档取色", () => {
    render(<ModuleDistributionChart modules={MODULES} />);
    const series = captured.option?.series as Array<{
      name: string;
      z?: number;
      itemStyle: { color: string };
      data: unknown[];
      label?: { show: boolean };
    }>;

    const clean = series.find((item) => item.name === "无缺陷")!;
    const defect = series.find((item) => item.name === "有缺陷")!;

    // 自下而上：docs(1) → web(3) → core(6)
    expect(clean.data).toEqual([1, 3, 6]);
    // 红段长度仍是缺陷条数，只是每条自带颜色
    expect(defect.data.map((item) => (item as { value: number }).value)).toEqual([0, 1, 4]);
    // 红段要盖在灰段之上，否则被整根灰条遮住
    expect(defect.z!).toBeGreaterThan(clean.z!);

    // core 4/6≈67% → 很高；web 1/3≈33% → 高；docs 0 → 无缺陷档
    const colors = defect.data.map(
      (item) => (item as { itemStyle: { color: string } }).itemStyle.color,
    );
    expect(colors).toEqual([
      RISK_BANDS[0].color,
      RISK_BANDS.find((band) => band.key === "high")!.color,
      RISK_BANDS.find((band) => band.key === "severe")!.color,
    ]);
    // 灰条用 divider 的色阶，不用更浅的容器色：后者和卡片底几乎同色，
    // 既看不出「这里有一根条」，图例里的小方块也像缺了一块
    expect(clean.itemStyle.color).toBe(FALLBACK_THEME.grid);
  });

  it("数值标签挂在总长度那一层，全部有缺陷的模块也不会丢", () => {
    render(<ModuleDistributionChart modules={MODULES} />);
    const series = captured.option?.series as Array<{
      name: string;
      label?: { show: boolean };
    }>;

    const clean = series.find((item) => item.name === "无缺陷")!;
    const defect = series.find((item) => item.name === "有缺陷")!;

    // 标签挂整根条，不挂某一段：某模块 100% 有缺陷时，红色那段的长度
    // 等于总长，而「无缺陷」段为 0——标签若挂在上层就没了
    expect(clean.label?.show).toBe(true);
    expect(defect.label).toBeUndefined();
  });

  it("图例列出实际用到的档位，并标出每档区间", () => {
    render(<ModuleDistributionChart modules={MODULES} />);

    // 图例改由 DOM 渲染：每档要带区间，而 ECharts 图例只能显示系列名
    const legend = screen.getByRole("list", { name: "风险档位图例" });
    const items = Array.from(legend.querySelectorAll("li"));
    // 第一项是条长说明，其后才是色块档位。
    // MODULES 只用到 很高 / 高 / 无缺陷 三档，其余档不该出现
    expect(items).toHaveLength(4);
    const text = items.map((item) => item.textContent);
    expect(text).toEqual(["条长 = 提交总数", "无缺陷0%", "高25–50%", "很高50–75%"]);
  });

  it("没有任何缺陷时不渲染多余档位", () => {
    render(
      <ModuleDistributionChart
        modules={[{ module: "core", commits: 5, high_risk_commits: 0, high_risk_share: 0 }]}
      />,
    );

    const legend = screen.getByRole("list", { name: "风险档位图例" });
    // 全是 0 缺陷时只剩「条长说明 + 无缺陷」两项，摆四档红只会让人以为有数据
    expect(Array.from(legend.querySelectorAll("li"))).toHaveLength(2);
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

    // 1 个模块有 220px 下限，40 个模块有 900px 上限
    expect(one).toBe("220px");
    expect(many).toBe("900px");
    expect(parseInt(five, 10)).toBeGreaterThan(220);
  });
});
