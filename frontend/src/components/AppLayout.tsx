import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { BRAND } from "../theme/tokens";

/** 页面标识：与 App 的视图枚举保持一致（debug 为临时调试页，测试后删除） */
export type PageKey = "repositories" | "risks" | "detail" | "dashboard" | "debug";
export type ThemeMode = "light" | "dark";

export interface HealthSummary {
  status: string;
  database: string;
  version: string;
}

interface AppLayoutProps {
  active: PageKey;
  /** 顶栏显示的仓库/提交上下文，如「仓库 #5」 */
  context?: string | null;
  onNavigate: (key: PageKey) => void;
  health?: HealthSummary | null;
  themeMode: ThemeMode;
  onToggleTheme: () => void;
  children: ReactNode;
}

interface NavItem {
  key: PageKey;
  label: string;
  hint: string;
  icon: "dashboard" | "repositories" | "risks";
}

const NAV_ITEMS: NavItem[] = [
  {
    key: "repositories",
    label: "仓库管理",
    hint: "接入与解析",
    icon: "repositories",
  },
  {
    key: "risks",
    label: "风险提交",
    hint: "优先审查清单",
    icon: "risks",
  },
  {
    key: "dashboard",
    label: "趋势概览",
    hint: "质量走向",
    icon: "dashboard",
  },
];

const PAGE_LABELS: Record<PageKey, string> = {
  repositories: "仓库管理",
  risks: "风险提交",
  detail: "提交详情",
  dashboard: "趋势概览",
};

function NavGlyph({ kind }: { kind: NavItem["icon"] }) {
  if (kind === "repositories") {
    return (
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <path d="M4 5.2 10 2l6 3.2-6 3.2-6-3.2Z" />
        <path d="m4 10 6 3.2 6-3.2M4 14.5l6 3.2 6-3.2" />
      </svg>
    );
  }
  if (kind === "risks") {
    return (
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <path d="M10 2.5 17 5.4v4.4c0 3.7-2.7 6.4-7 7.7-4.3-1.3-7-4-7-7.7V5.4L10 2.5Z" />
        <path d="M10 6.5v4.2M10 13.5h.01" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <path d="M3 17V9M10 17V3M17 17v-5" />
      <path d="M2 17h16" />
    </svg>
  );
}

function ThemeGlyph({ mode }: { mode: ThemeMode }) {
  return mode === "dark" ? (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <circle cx="10" cy="10" r="3.4" />
      <path d="M10 2.2v1.7M10 16.1v1.7M2.2 10h1.7M16.1 10h1.7M4.5 4.5l1.2 1.2M14.3 14.3l1.2 1.2M15.5 4.5l-1.2 1.2M5.7 14.3l-1.2 1.2" />
    </svg>
  ) : (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <path d="M16.4 12.4A6.8 6.8 0 0 1 7.6 3.6 7 7 0 1 0 16.4 12.4Z" />
    </svg>
  );
}

function CollapseGlyph({ collapsed }: { collapsed: boolean }) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      className={collapsed ? "is-collapsed" : undefined}
    >
      <path d="m12.5 5-5 5 5 5" />
    </svg>
  );
}

/**
 * 全站工作台外壳。
 *
 * 桌面端使用固定侧边栏承载导航与运行环境信息，主区域只保留业务内容；
 * 窄屏时侧栏折叠成横向导航，避免在小屏上挤占内容宽度。
 */
export function AppLayout({
  active,
  context,
  onNavigate,
  health,
  themeMode,
  onToggleTheme,
  children,
}: AppLayoutProps) {
  const selectedKey = active === "detail" ? "risks" : active;
  const online = health?.status === "ok";
  const [collapsed, setCollapsed] = useState(() => {
    if (typeof window === "undefined") return false;
    return window.localStorage.getItem("jit-sidebar-collapsed") === "true";
  });

  useEffect(() => {
    window.localStorage.setItem("jit-sidebar-collapsed", String(collapsed));
  }, [collapsed]);

  return (
    <div className={collapsed ? "app-shell is-collapsed" : "app-shell"}>
      <aside className={collapsed ? "app-sidebar is-collapsed" : "app-sidebar"}>
        <div className="sidebar-head">
          <button
            type="button"
            className="sidebar-brand"
            onClick={() => onNavigate("repositories")}
            title="返回仓库管理"
          >
            <span className="sidebar-brand-mark">JIT</span>
            <span className="sidebar-brand-copy">
              <strong>缺陷预测</strong>
              <span>Quality Intelligence</span>
            </span>
          </button>
          <div className="sidebar-head-actions">
            <button
              type="button"
              className="sidebar-icon-button"
              onClick={onToggleTheme}
              title={themeMode === "dark" ? "切换到浅色模式" : "切换到深色模式"}
              aria-label={themeMode === "dark" ? "切换到浅色模式" : "切换到深色模式"}
            >
              <ThemeGlyph mode={themeMode} />
            </button>
            <button
              type="button"
              className="sidebar-icon-button sidebar-collapse"
              onClick={() => setCollapsed((value) => !value)}
              title={collapsed ? "展开侧栏" : "收起侧栏"}
              aria-label={collapsed ? "展开侧栏" : "收起侧栏"}
              aria-expanded={!collapsed}
            >
              <CollapseGlyph collapsed={collapsed} />
            </button>
          </div>
        </div>

        <div className="sidebar-section-label">工作台</div>
        <nav className="sidebar-nav" aria-label="主导航">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.key}
              type="button"
              className={
                item.key === selectedKey
                  ? "sidebar-nav-item is-active"
                  : "sidebar-nav-item"
              }
              aria-current={item.key === selectedKey ? "page" : undefined}
              onClick={() => onNavigate(item.key)}
              title={collapsed ? item.label : undefined}
            >
              <span className="sidebar-nav-icon">
                <NavGlyph kind={item.icon} />
              </span>
              <span className="sidebar-nav-copy">
                <strong>{item.label}</strong>
                <span>{item.hint}</span>
              </span>
            </button>
          ))}
        </nav>

        <div className="sidebar-spacer" />

        <div className="sidebar-context-card">
          <span className="sidebar-card-kicker">当前上下文</span>
          <strong>{context ?? "全部仓库"}</strong>
          <p>指标与风险均只读取当前工作区数据</p>
        </div>

        <div className="sidebar-runtime" aria-label="运行环境状态">
          <span
            className={online ? "runtime-dot is-online" : "runtime-dot"}
            aria-hidden="true"
          />
          <span>{online ? "服务运行中" : "服务未连接"}</span>
          <span className="sidebar-runtime-meta">
            {online
              ? health?.database === "ok"
                ? `API v${health.version}`
                : "数据库异常"
              : "请启动后端"}
          </span>
        </div>

        <div className="sidebar-account">
          <span className="sidebar-avatar" aria-hidden="true">
            J
          </span>
          <span className="sidebar-account-copy">
            <strong>评审工作区</strong>
            <span>本地演示环境</span>
          </span>
        </div>
      </aside>

      <div className="app-main">
        <header className="app-topbar">
          <div className="app-breadcrumbs">
            <span>JIT Workspace</span>
            <span className="breadcrumb-separator">/</span>
            <strong>{PAGE_LABELS[active]}</strong>
          </div>
          <div className="app-topbar-tail">
            <span className="topbar-insight">提交级质量守门</span>
            <span className="topbar-context">{context ?? "未选择仓库"}</span>
          </div>
        </header>

        <main className="app-content">
          <div className="app-content-inner">{children}</div>
        </main>
      </div>
    </div>
  );
}
