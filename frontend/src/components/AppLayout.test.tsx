// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppLayout } from "./AppLayout";

beforeEach(() => {
  window.localStorage.clear();
  Object.defineProperty(window, "scrollY", {
    configurable: true,
    writable: true,
    value: 0,
  });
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

  it("顶栏提供全局仓库选择，并支持切换回全部仓库", async () => {
    const onSelectRepository = vi.fn();
    renderLayout({
      repositories: [
        { value: 7, label: "#7 eclipse-jgit/jgit.git" },
        { value: 8, label: "#8 apache/activemq.git" },
      ],
      repositoryId: 7,
      allowAllRepositories: true,
      onSelectRepository,
    });

    const select = screen.getByRole("combobox", { name: "全局仓库选择" });
    fireEvent.mouseDown(select);
    fireEvent.click(await screen.findByText("全部仓库"));

    expect(onSelectRepository).toHaveBeenCalledWith(null);
  });

  it("提供上一级页面时显示顶栏返回入口", () => {
    const onBack = vi.fn();
    renderLayout({ onBack });

    fireEvent.click(screen.getByRole("button", { name: "返回上一级页面" }));
    expect(onBack).toHaveBeenCalledTimes(1);
  });

  it("向下滚动隐藏顶栏，向上滚动恢复且隐藏时不可聚焦", async () => {
    const { container } = renderLayout();
    const topbar = container.querySelector(".app-topbar");

    window.scrollY = 600;
    fireEvent.scroll(window);
    await waitFor(() => expect(topbar?.classList.contains("is-hidden")).toBe(true));
    expect(topbar?.getAttribute("aria-hidden")).toBe("true");
    expect(topbar?.hasAttribute("inert")).toBe(true);

    window.scrollY = 420;
    fireEvent.scroll(window);
    await waitFor(() => expect(topbar?.classList.contains("is-hidden")).toBe(false));
    expect(topbar?.hasAttribute("inert")).toBe(false);

    window.scrollY = 0;
    fireEvent.scroll(window);
    expect(topbar?.classList.contains("is-hidden")).toBe(false);
  });

  it("演示模式有持续标识并可关闭", () => {
    const onToggleDemo = vi.fn();
    renderLayout({ demoMode: true, onToggleDemo });

    expect(screen.getByText(/演示模式：训练、评估、预测和模型管理/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "关闭演示模式" }));
    expect(onToggleDemo).toHaveBeenCalledTimes(1);
  });

  it("受控侧栏把收起/展开意图交给外层偏好", () => {
    const onToggleCollapsed = vi.fn();
    renderLayout({ collapsed: true, onToggleCollapsed });

    fireEvent.click(screen.getByRole("button", { name: "展开侧栏" }));
    expect(onToggleCollapsed).toHaveBeenCalledWith(false);
  });

  it("窄屏菜单按钮打开抽屉导航", async () => {
    renderLayout();
    fireEvent.click(screen.getByRole("button", { name: "打开导航菜单" }));

    expect(await screen.findByText("工作台导航")).toBeTruthy();
    expect(screen.getAllByRole("navigation", { name: "主导航" }).length).toBeGreaterThan(1);
  });

  it("导航按钮保留页面切换回调", () => {
    const onNavigate = vi.fn();
    renderLayout({ onNavigate });

    fireEvent.click(screen.getByRole("button", { name: /趋势概览/ }));
    expect(onNavigate).toHaveBeenCalledWith("dashboard");
  });

  it("十个页面条目齐全，并按业务分组", () => {
    renderLayout();

    const nav = screen.getByRole("navigation", { name: "主导航" });
    for (const label of [
      "仓库管理",
      "数据集",
      "风险提交",
      "趋势概览",
      "模型训练",
      "模型评估",
      "模型管理",
      "预测",
      "调试台",
    ]) {
      // 锚定开头：否则「数据集」会同时匹配到「预测 / 选数据集」这一条的说明文字
      expect(within(nav).getByRole("button", { name: new RegExp(`^${label}`) })).toBeTruthy();
    }

    for (const group of ["数据准备", "模型构建", "预测与审查", "质量复盘", "验收与调试"]) {
      expect(within(nav).getByText(group)).toBeTruthy();
    }
  });

  it("调试台标注为临时页面", () => {
    renderLayout();

    const nav = screen.getByRole("navigation", { name: "主导航" });
    const debugItem = within(nav).getByRole("button", { name: /调试台/ });
    expect(within(debugItem).getByText("临时")).toBeTruthy();
  });

  it("详情页高亮「风险提交」而不是自己", () => {
    renderLayout({ active: "detail" });

    const active = screen
      .getByRole("navigation", { name: "主导航" })
      .querySelector(".sidebar-nav-item.is-active");
    expect(active?.textContent).toContain("风险提交");
  });

  it("传入用户时侧栏显示昵称，未传时显示本地演示环境", () => {
    const { rerender } = renderLayout();
    expect(screen.getByText("本地演示环境")).toBeTruthy();

    rerender(
      <AppLayout
        active="repositories"
        onNavigate={() => {}}
        themeMode="light"
        onToggleTheme={() => {}}
        user={{ username: "evaluator", display_name: "评审员甲" }}
        onSignOut={() => {}}
      >
        <div>页面内容</div>
      </AppLayout>,
    );
    expect(screen.getByText("评审员甲")).toBeTruthy();
  });

  it("提供了退出回调才显示用户菜单和退出入口", async () => {
    const onSignOut = vi.fn();
    const { rerender } = renderLayout({ onSignOut });

    fireEvent.click(screen.getByRole("button", { name: "用户菜单" }));
    fireEvent.click(await screen.findByText("退出登录"));
    expect(onSignOut).toHaveBeenCalledTimes(1);

    rerender(
      <AppLayout
        active="repositories"
        onNavigate={() => {}}
        themeMode="light"
        onToggleTheme={() => {}}
      >
        <div>页面内容</div>
      </AppLayout>,
    );
    expect(screen.queryByRole("button", { name: "用户菜单" })).toBeNull();
  });
});
