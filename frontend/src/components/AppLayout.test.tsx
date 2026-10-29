// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppLayout } from "./AppLayout";

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(cleanup);

function renderLayout(overrides: Partial<Parameters<typeof AppLayout>[0]> = {}) {
  return render(
    <AppLayout
      active="repositories"
      context="仓库 #5"
      onNavigate={() => {}}
      themeMode="light"
      onToggleTheme={() => {}}
      health={{ status: "ok", database: "ok", version: "0.1.0" }}
      {...overrides}
    >
      <div>页面内容</div>
    </AppLayout>,
  );
}

describe("AppLayout", () => {
  it("可以收起和展开侧栏，并记住选择", () => {
    const { container } = renderLayout();
    const shell = container.querySelector(".app-shell");

    fireEvent.click(screen.getByRole("button", { name: "收起侧栏" }));
    expect(shell?.classList.contains("is-collapsed")).toBe(true);
    expect(window.localStorage.getItem("jit-sidebar-collapsed")).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "展开侧栏" }));
    expect(shell?.classList.contains("is-collapsed")).toBe(false);
    expect(window.localStorage.getItem("jit-sidebar-collapsed")).toBe("false");
  });

  it("主题切换按钮触发全局主题回调", () => {
    const onToggleTheme = vi.fn();
    renderLayout({ onToggleTheme });

    fireEvent.click(screen.getByRole("button", { name: "切换到深色模式" }));
    expect(onToggleTheme).toHaveBeenCalledTimes(1);
  });

  it("导航按钮保留页面切换回调", () => {
    const onNavigate = vi.fn();
    renderLayout({ onNavigate });

    fireEvent.click(screen.getByRole("button", { name: /趋势概览/ }));
    expect(onNavigate).toHaveBeenCalledWith("dashboard");
  });
});
