// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Pagination } from "./Pagination";

afterEach(cleanup);

describe("Pagination", () => {
  it("只有一页且停在第一页时不渲染", () => {
    const { container } = render(
      <Pagination page={1} size={20} total={5} onChange={() => {}} />,
    );
    expect(container.querySelector(".pager")).toBeNull();
  });

  it("多页时展示页码与总数", () => {
    render(<Pagination page={2} size={20} total={2000} onChange={() => {}} />);
    expect(screen.getByText(/第 2 \/ 100 页 · 共 2000 条/)).toBeTruthy();
  });

  it("第一页禁用「上一页」，最后一页禁用「下一页」", () => {
    const { unmount } = render(
      <Pagination page={1} size={20} total={40} onChange={() => {}} />,
    );
    expect(screen.getByText("上一页").hasAttribute("disabled")).toBe(true);
    expect(screen.getByText("下一页").hasAttribute("disabled")).toBe(false);
    unmount();

    render(<Pagination page={2} size={20} total={40} onChange={() => {}} />);
    expect(screen.getByText("下一页").hasAttribute("disabled")).toBe(true);
  });

  it("点击按钮回传目标页码", () => {
    const onChange = vi.fn();
    // total 60 → 3 页，停在第 2 页时前后都可点
    render(<Pagination page={2} size={20} total={60} onChange={onChange} />);
    fireEvent.click(screen.getByText("上一页"));
    expect(onChange).toHaveBeenCalledWith(1);
    fireEvent.click(screen.getByText("下一页"));
    expect(onChange).toHaveBeenCalledWith(3);
  });

  it("页码越界时仍渲染，便于用户返回", () => {
    // total 5 只有 1 页，但当前停在越界的第 3 页
    render(<Pagination page={3} size={20} total={5} onChange={() => {}} />);
    expect(screen.getByText(/第 3 \/ 1 页/)).toBeTruthy();
    expect(screen.getByText("上一页").hasAttribute("disabled")).toBe(false);
    expect(screen.getByText("下一页").hasAttribute("disabled")).toBe(true);
  });
});
