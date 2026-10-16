// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { RiskFactor } from "../api/types";
import { ContributionBar } from "./ContributionBar";

afterEach(cleanup);

function factor(overrides: Partial<RiskFactor> = {}): RiskFactor {
  return {
    feature: "NF 修改文件数",
    value: 3,
    contribution: 0.82,
    description: "修改文件数偏多，缺陷引入可能性上升",
    ...overrides,
  };
}

describe("ContributionBar", () => {
  it("无归因数据时给出说明，而不是空白区域", () => {
    render(<ContributionBar factors={[]} />);
    expect(screen.getByText(/暂无可用的风险因素归因数据/)).toBeTruthy();
  });

  it("渲染特征名、贡献度与自然语言说明", () => {
    render(<ContributionBar factors={[factor()]} />);
    expect(screen.getByText("NF 修改文件数")).toBeTruthy();
    expect(screen.getByText("+0.82")).toBeTruthy();
    expect(screen.getByText("修改文件数偏多，缺陷引入可能性上升")).toBeTruthy();
  });

  it("按贡献度排序，最大影响排在最前", () => {
    const { container } = render(
      <ContributionBar
        factors={[
          factor({ feature: "小影响", contribution: 0.2 }),
          factor({ feature: "大影响", contribution: 0.9 }),
        ]}
      />,
    );
    const names = Array.from(container.querySelectorAll(".contrib-name")).map(
      (el) => el.textContent,
    );
    expect(names).toEqual(["大影响", "小影响"]);
  });

  it("条形宽度按最大贡献归一化，最大项为 100%", () => {
    const { container } = render(
      <ContributionBar
        factors={[
          factor({ feature: "A", contribution: 1 }),
          factor({ feature: "B", contribution: 0.5 }),
        ]}
      />,
    );
    const widths = Array.from(container.querySelectorAll(".contrib-fill")).map(
      (el) => (el as HTMLElement).style.width,
    );
    expect(widths).toEqual(["100%", "50%"]);
  });

  it("负贡献用降低风险的颜色类，不与正向混用", () => {
    const { container } = render(
      <ContributionBar
        factors={[
          factor({ feature: "推高", contribution: 0.5 }),
          factor({ feature: "降低", contribution: -0.9 }),
        ]}
      />,
    );
    expect(container.querySelectorAll(".contrib-fill.is-neg")).toHaveLength(1);
    expect(container.querySelectorAll(".contrib-fill.is-pos")).toHaveLength(1);
    // -0.9 绝对值最大，应排在最前
    const first = container.querySelector(".contrib-name");
    expect(first?.textContent).toBe("降低");
  });

  it("缺少说明文本的条目仍渲染，不报错", () => {
    render(<ContributionBar factors={[factor({ description: "" })]} />);
    expect(screen.getByText("NF 修改文件数")).toBeTruthy();
    expect(screen.queryByText(/偏多/)).toBeNull();
  });
});
