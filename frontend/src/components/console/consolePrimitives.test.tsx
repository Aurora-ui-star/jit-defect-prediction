// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { DataState } from "./DataState";
import { FilterBar } from "./FilterBar";
import { PageFrame } from "./PageFrame";
import { SectionCard } from "./SectionCard";

afterEach(cleanup);

describe("console primitives", () => {
  it("PageFrame 统一渲染标题、说明、上下文和主操作", () => {
    render(
      <PageFrame
        eyebrow="风险审查"
        title="风险提交"
        description="按概率优先处理"
        actions={<button type="button">导出</button>}
      >
        <div>页面内容</div>
      </PageFrame>,
    );

    expect(screen.getByRole("heading", { name: "风险提交" })).toBeTruthy();
    expect(screen.getByText("按概率优先处理")).toBeTruthy();
    expect(screen.getByRole("button", { name: "导出" })).toBeTruthy();
    expect(screen.getByText("页面内容")).toBeTruthy();
  });

  it("SectionCard 在没有标题时仍然渲染内容", () => {
    render(
      <SectionCard>
        <p>无标题内容</p>
      </SectionCard>,
    );
    expect(screen.getByText("无标题内容")).toBeTruthy();
  });

  it("FilterBar 提供可访问的分组名称", () => {
    render(
      <FilterBar label="风险筛选">
        <label>
          等级
          <select aria-label="风险等级" />
        </label>
      </FilterBar>,
    );
    expect(screen.getByRole("group", { name: "风险筛选" })).toBeTruthy();
  });

  it.each([
    ["loading", "正在加载"],
    ["empty", "暂无数据"],
    ["error", "加载失败"],
    ["blocked", "暂不可用"],
  ] as const)("DataState 覆盖 %s 状态", (kind, title) => {
    render(<DataState kind={kind} message={`${kind} message`} />);
    expect(screen.getByText(title)).toBeTruthy();
    expect(screen.getByText(`${kind} message`)).toBeTruthy();
    expect(screen.getByRole(kind === "error" ? "alert" : "status")).toBeTruthy();
  });
});
