// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { RiskFactor } from "../api/types";
import { ShapChart } from "./ShapChart";

afterEach(cleanup);

function factor(overrides: Partial<RiskFactor> = {}): RiskFactor {
  return {
    feature: "NF 修改文件数",
    value: 3,
    contribution: 0.82,
    description: "改动面较大",
    ...overrides,
  };
}

describe("ShapChart", () => {
  it("无归因数据时给出说明，不留空白", () => {
    render(<ShapChart factors={[]} />);
    expect(screen.getByText(/暂无可用的风险因素归因数据/)).toBeTruthy();
  });

  it("拆出特征短名与中文含义两段显示", () => {
    const { container } = render(<ShapChart factors={[factor()]} />);
    expect(container.querySelector(".shap-name")?.textContent).toBe("NF");
    expect(container.querySelector(".shap-meaning")?.textContent).toBe("修改文件数");
  });

  it("展示带符号的贡献值", () => {
    render(<ShapChart factors={[factor({ contribution: 0.82 })]} />);
    expect(screen.getByText("+0.82")).toBeTruthy();
  });

  it("负贡献用负号，不显示为正", () => {
    render(<ShapChart factors={[factor({ contribution: -0.41 })]} />);
    expect(screen.getByText("-0.41")).toBeTruthy();
  });

  it("按贡献度绝对值降序，最大影响在最上", () => {
    const { container } = render(
      <ShapChart
        factors={[
          factor({ feature: "LA 新增代码行数", contribution: 0.2 }),
          factor({ feature: "NF 修改文件数", contribution: -0.9 }),
        ]}
      />,
    );
    const names = Array.from(container.querySelectorAll(".shap-name")).map(
      (el) => el.textContent,
    );
    expect(names).toEqual(["NF", "LA"]);
  });

  it("正贡献条从零轴向右、负贡献条向左", () => {
    const { container } = render(
      <ShapChart
        factors={[
          factor({ feature: "NF 修改文件数", contribution: 0.5 }),
          factor({ feature: "EXP 总体经验", contribution: -0.5 }),
        ]}
      />,
    );
    const bars = Array.from(container.querySelectorAll(".shap-bar")) as HTMLElement[];
    // 正值：左边缘落在 50%（零轴）
    expect(bars[0].style.left).toBe("50%");
    // 负值：左边缘在零轴左侧
    expect(parseFloat(bars[1].style.left)).toBeLessThan(50);
  });

  it("最多显示 7 行，超出部分截断", () => {
    const many = Array.from({ length: 12 }, (_, index) =>
      factor({ feature: `F${index} 特征${index}`, contribution: (12 - index) / 10 }),
    );
    const { container } = render(<ShapChart factors={many} />);
    expect(container.querySelectorAll(".shap-row")).toHaveLength(7);
  });

  it("渲染正负方向的图例", () => {
    render(<ShapChart factors={[factor()]} />);
    expect(screen.getByText(/推高缺陷概率/)).toBeTruthy();
    expect(screen.getByText(/降低缺陷概率/)).toBeTruthy();
  });
});
