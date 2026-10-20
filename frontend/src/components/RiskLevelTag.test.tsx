// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RiskLevelTag } from "./RiskLevelTag";

afterEach(cleanup);

describe("RiskLevelTag", () => {
  it("渲染中文等级文字", () => {
    render(<RiskLevelTag level="HIGH" />);
    expect(screen.getByText("高风险")).toBeTruthy();
  });

  it("按等级套用对应颜色类名", () => {
    render(<RiskLevelTag level="MEDIUM" />);
    expect(screen.getByText("中风险").className).toContain("tag-medium");
  });

  it("三个等级都能渲染且类名互不相同", () => {
    const { container } = render(
      <>
        <RiskLevelTag level="HIGH" />
        <RiskLevelTag level="MEDIUM" />
        <RiskLevelTag level="LOW" />
      </>,
    );
    const classNames = Array.from(container.querySelectorAll(".tag")).map((el) => el.className);
    expect(classNames).toEqual(["tag tag-high", "tag tag-medium", "tag tag-low"]);
  });
});
