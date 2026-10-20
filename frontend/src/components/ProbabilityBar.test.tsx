// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ProbabilityBar } from "./ProbabilityBar";

afterEach(cleanup);

describe("ProbabilityBar", () => {
  it("把概率渲染为整数百分数", () => {
    render(<ProbabilityBar value={0.92} level="HIGH" />);
    expect(screen.getByText("92%")).toBeTruthy();
  });

  it("条形宽度与概率成正比", () => {
    const { container } = render(<ProbabilityBar value={0.45} level="MEDIUM" />);
    const fill = container.querySelector(".prob-fill") as HTMLElement;
    expect(fill.style.width).toBe("45%");
  });

  it("条形与数字按风险等级着色", () => {
    const { container } = render(<ProbabilityBar value={0.8} level="HIGH" />);
    const fill = container.querySelector(".prob-fill") as HTMLElement;
    // 高风险红
    expect(fill.style.background).toBe("rgb(245, 34, 45)");
  });

  it("超出 0~1 的取值被夹紧，不画出超长条", () => {
    const { container } = render(<ProbabilityBar value={1.7} level="HIGH" />);
    const fill = container.querySelector(".prob-fill") as HTMLElement;
    expect(fill.style.width).toBe("100%");
    expect(screen.getByText("100%")).toBeTruthy();
  });

  it("负值夹到 0", () => {
    const { container } = render(<ProbabilityBar value={-0.3} level="LOW" />);
    const fill = container.querySelector(".prob-fill") as HTMLElement;
    expect(fill.style.width).toBe("0%");
  });

  it("非法数值按 0 处理，不产生 NaN 宽度", () => {
    const { container } = render(<ProbabilityBar value={Number.NaN} level="LOW" />);
    const fill = container.querySelector(".prob-fill") as HTMLElement;
    expect(fill.style.width).toBe("0%");
    expect(fill.style.width).not.toContain("NaN");
  });

  it("0% 与 100% 两个边界都能正确显示", () => {
    const { unmount } = render(<ProbabilityBar value={0} level="LOW" />);
    expect(screen.getByText("0%")).toBeTruthy();
    unmount();

    render(<ProbabilityBar value={1} level="HIGH" />);
    expect(screen.getByText("100%")).toBeTruthy();
  });
});
