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

describe("ModuleDistributionChart —— 模块名可辨识", () => {
  /** 取 yAxis 上标签格式化函数的返回值。 */
  function labelFor(module: string): string {
    const yAxis = (captured.option?.yAxis ?? {}) as {
      axisLabel?: { formatter?: (value: string) => string };
    };
    const formatter = yAxis.axisLabel?.formatter;
    if (!formatter) throw new Error("yAxis 未提供 formatter");
    return formatter(module);
  }

  /** 造一个最小的模块项。 */
  function item(module: string) {
    return { module, commits: 10, high_risk_commits: 3, high_risk_share: 0.3 };
  }

  it("剥掉共有的包前缀，只留有区分度的部分", () => {
    // 真实数据：jgit 的 38 个模块全都挂在 org.eclipse.jgit 下，
    // 这段前缀重复 38 次、不携带任何区分信息
    render(
      <ModuleDistributionChart
        modules={[
          item("org.eclipse.jgit.ssh.apache"),
          item("org.eclipse.jgit.lfs.server"),
          item("org.eclipse.jgit.pgm.test"),
        ]}
      />,
    );

    expect(labelFor("org.eclipse.jgit.ssh.apache")).toBe("ssh.apache");
    expect(labelFor("org.eclipse.jgit.lfs.server")).toBe("lfs.server");
    expect(labelFor("org.eclipse.jgit.pgm.test")).toBe("pgm.test");
  });

  it("剥前缀后仍不重名：`*server.ee8` 与 `*test.ee8` 必须能区分", () => {
    // 这组是「只取末两段」方案会撞车的真实反例：
    // 末两段都是 server.ee8 / test.ee8，但完整名不同
    const modules = [
      item("org.eclipse.jgit.http.server.ee8"),
      item("org.eclipse.jgit.lfs.server.ee8"),
      item("org.eclipse.jgit.http.test.ee8"),
      item("org.eclipse.jgit.lfs.server.test.ee8"),
    ];
    render(<ModuleDistributionChart modules={modules} />);

    const labels = modules.map((m) => labelFor(m.module));
    expect(new Set(labels).size).toBe(labels.length);
    expect(labels).toEqual([
      "http.server.ee8",
      "lfs.server.ee8",
      "http.test.ee8",
      "lfs.server.test.ee8",
    ]);
  });

  it("非 Java 包的模块名原样保留", () => {
    // 真实数据里混着这些：它们不以包名形式出现，不该被切
    render(
      <ModuleDistributionChart
        modules={[
          item("org.eclipse.jgit.pgm"),
          item("Documentation"),
          item("(root)"),
          item(".github"),
          item("lib"),
        ]}
      />,
    );

    expect(labelFor("Documentation")).toBe("Documentation");
    expect(labelFor("(root)")).toBe("(root)");
    expect(labelFor(".github")).toBe(".github");
    expect(labelFor("lib")).toBe("lib");
  });

  it("不在公共前缀下的包名保持完整，不被误切", () => {
    // 换了仓库时前缀可能不同；不能按「段数」硬切，要按真实的公共前缀判断
    render(
      <ModuleDistributionChart
        modules={[item("org.eclipse.jgit.pgm"), item("com.example.tool")]}
      />,
    );

    expect(labelFor("com.example.tool")).toBe("com.example.tool");
  });

  it("恰好等于公共前缀的模块显示为「(顶层)」", () => {
    render(
      <ModuleDistributionChart
        modules={[item("org.eclipse.jgit"), item("org.eclipse.jgit.pgm")]}
      />,
    );

    expect(labelFor("org.eclipse.jgit")).toBe("(顶层)");
  });
});
