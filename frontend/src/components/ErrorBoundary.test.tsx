// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function Boom(): never {
  throw new Error("渲染期爆炸");
}

describe("ErrorBoundary", () => {
  it("正常渲染时原样透出子节点", () => {
    render(
      <ErrorBoundary>
        <p>控制台正常内容</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText("控制台正常内容")).toBeTruthy();
  });

  it("子节点抛出异常时显示错误面板而不是白屏", () => {
    // React 会把捕获到的异常再打到 console.error，这里静音避免测试输出噪音
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );
    expect(screen.getByText("页面出错了")).toBeTruthy();
    expect(screen.getByText("渲染期爆炸")).toBeTruthy();
    expect(screen.getByRole("button", { name: "重新加载" })).toBeTruthy();
  });

  it("错误面板提供复制堆栈入口", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const { container } = render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );
    expect(container.querySelector(".ant-typography-copy")).toBeTruthy();
  });
});
