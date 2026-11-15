import { Drawer, Dropdown, Select } from "antd";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import type { AuthUser } from "../api/auth";

import { PAGE_LABELS } from "./pageLabels";

/**
 * 页面标识：与 App 的视图枚举保持一致。
 *
 * 扩展而不重命名既有值——`App.tsx` 的 `PAGE_LABELS`、URL 参数与既有用例都引用这些字面量，
 * 改名会牵出一串与本变更无关的改动。
 * `debug` 为临时调试页（变更 add-debug-console，测试后删除）。
 */
export type PageKey =
  | "repositories"
  | "risks"
  | "detail"
  | "dashboard"
  | "datasets"
  | "training"
  | "evaluation"
  | "models"
  | "predict"
  | "gridcheck"
  | "debug";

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
  /** 全局仓库选择器选项；传入后顶栏直接提供仓库切换。 */
  repositories?: { value: number; label: string }[];
  repositoryId?: number | null;
  allowAllRepositories?: boolean;
  onSelectRepository?: (repositoryId: number | null) => void;
  onNavigate: (key: PageKey) => void;
  /** 返回当前页面的上一级；根页面不传 */
  onBack?: () => void;
  health?: HealthSummary | null;
  themeMode: ThemeMode;
  onToggleTheme: () => void;
  /** 当前侧栏是否收起；传入时由外层控制，不传则使用组件内部状态 */
  collapsed?: boolean;
  onToggleCollapsed?: (collapsed: boolean) => void;
  /** 用户偏好暂时无法同步时的非阻塞提示 */
  preferencesNotice?: string | null;
  /** 是否处于显式演示模式 */
  demoMode?: boolean;
  onToggleDemo?: () => void;
  /** 已登录用户；未启用登录或未登录时为 null */
  user?: AuthUser | null;
  /** 退出登录；未启用登录时不传，侧栏不显示退出入口 */
  onSignOut?: () => void;
  children: ReactNode;
}

type NavIcon =
  | "dashboard"
  | "repositories"
  | "risks"
  | "datasets"
  | "training"
  | "evaluation"
  | "models"
  | "predict"
  | "gridcheck"
  | "debug";

interface NavItem {
  key: PageKey;
  label: string;
  hint: string;
  icon: NavIcon;
  /** 临时页面的标识，如「临时」 */
  badge?: string;
}

interface NavGroup {
  /** 分组标题，侧栏收起时不显示 */
  title: string;
  items: NavItem[];
}

/**
 * 导航按 JIT 实际工作流排序：
 * 数据准备 → 模型构建 → 预测与审查 → 质量复盘 → 验收调试。
 *
 * 研究工具通常按「训练完成后再预测、预测完成后再审查」组织操作；
 * 侧栏如果先放风险页，会让首次使用者误以为没有模型也能直接审查。
 */
const NAV_GROUPS: NavGroup[] = [
  {
    title: "数据准备",
    items: [
      { key: "repositories", label: "仓库管理", hint: "接入与解析", icon: "repositories" },
      { key: "datasets", label: "数据集", hint: "样本与清洗", icon: "datasets" },
    ],
  },
  {
    title: "模型构建",
    items: [
      { key: "training", label: "模型训练", hint: "算法与超参", icon: "training" },
      { key: "evaluation", label: "模型评估", hint: "阈值与指标", icon: "evaluation" },
      { key: "models", label: "模型管理", hint: "对比与生效", icon: "models" },
    ],
  },
  {
    title: "预测与审查",
    items: [
      { key: "predict", label: "预测", hint: "批量打分", icon: "predict" },
      { key: "risks", label: "风险提交", hint: "优先审查清单", icon: "risks" },
    ],
  },
  {
    title: "质量复盘",
    items: [{ key: "dashboard", label: "趋势概览", hint: "质量走向", icon: "dashboard" }],
  },
  {
    title: "验收与调试",
    items: [
      {
        key: "gridcheck",
        label: "九宫格自检",
        hint: "验收对照",
        icon: "gridcheck",
        badge: "验收",
      },
      { key: "debug", label: "调试台", hint: "临时，测试后删除", icon: "debug", badge: "临时" },
    ],
  },
];

/** 详情页在导航里归属「风险提交」，高亮那一项而不是自己。 */
function navKeyOf(active: PageKey): PageKey {
  return active === "detail" ? "risks" : active;
}

function NavGlyph({ kind }: { kind: NavIcon }) {
  switch (kind) {
    case "repositories":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M4 5.2 10 2l6 3.2-6 3.2-6-3.2Z" />
          <path d="m4 10 6 3.2 6-3.2M4 14.5l6 3.2 6-3.2" />
        </svg>
      );
    case "datasets":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <ellipse cx="10" cy="5" rx="6.2" ry="2.6" />
          <path d="M3.8 5v10c0 1.4 2.8 2.6 6.2 2.6s6.2-1.2 6.2-2.6V5" />
          <path d="M3.8 10c0 1.4 2.8 2.6 6.2 2.6s6.2-1.2 6.2-2.6" />
        </svg>
      );
    case "risks":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M10 2.5 17 5.4v4.4c0 3.7-2.7 6.4-7 7.7-4.3-1.3-7-4-7-7.7V5.4L10 2.5Z" />
          <path d="M10 6.5v4.2M10 13.5h.01" />
        </svg>
      );
    case "dashboard":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M3 17V9M10 17V3M17 17v-5" />
          <path d="M2 17h16" />
        </svg>
      );
    case "training":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M10 3.2a5.4 5.4 0 0 0-3 9.9v2.1h6v-2.1a5.4 5.4 0 0 0-3-9.9Z" />
          <path d="M8 18h4M8.4 12.6h3.2" />
        </svg>
      );
    case "evaluation":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M4 16V4M4 16h13" />
          <path d="m7 13 3-3.4 2.4 2L17 6" />
        </svg>
      );
    case "models":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <rect x="2.6" y="6.4" width="6" height="6" rx="1.2" />
          <rect x="11.4" y="2.6" width="6" height="6" rx="1.2" />
          <rect x="11.4" y="11.4" width="6" height="6" rx="1.2" />
          <path d="M8.6 9.4h2.8M8.6 9.4V14h2.8" />
        </svg>
      );
    case "predict":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M3 10h4.2l2-5 2.6 10 2-5H17" />
        </svg>
      );
    case "gridcheck":
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <rect x="3" y="3" width="5.4" height="5.4" rx="1.2" />
          <rect x="11.6" y="3" width="5.4" height="5.4" rx="1.2" />
          <rect x="3" y="11.6" width="5.4" height="5.4" rx="1.2" />
          <path d="m12 14.4 1.6 1.6 3-3.2" />
        </svg>
      );
    default:
      return (
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M7.2 6.4 3.6 10l3.6 3.6M12.8 6.4 16.4 10l-3.6 3.6" />
        </svg>
      );
  }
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

const WORKFLOW_STEPS: { key: PageKey; label: string }[] = [
  { key: "repositories", label: "接入仓库" },
  { key: "datasets", label: "检查数据" },
  { key: "training", label: "训练模型" },
  { key: "evaluation", label: "评估指标" },
  { key: "models", label: "设置默认" },
  { key: "predict", label: "批量预测" },
  { key: "risks", label: "审查风险" },
  { key: "dashboard", label: "复盘趋势" },
];

/** 全局流程条：让用户始终知道当前处于 JIT 工作流的哪一步。 */
function WorkflowGuide({
  active,
  onNavigate,
}: {
  active: PageKey;
  onNavigate: (key: PageKey) => void;
}) {
  const current = navKeyOf(active);
  const currentIndex = WORKFLOW_STEPS.findIndex((step) => step.key === current);
  return (
    <nav className="workflow-guide" aria-label="系统使用流程">
      <span className="workflow-guide-title">使用流程</span>
      <ol className="workflow-guide-steps">
        {WORKFLOW_STEPS.map((step, index) => {
          const state =
            index === currentIndex ? "is-current" : index < currentIndex ? "is-done" : "";
          return (
            <li key={step.key} className={state || undefined}>
              <button type="button" onClick={() => onNavigate(step.key)}>
                <span className="workflow-step-index">{index + 1}</span>
                <span>{step.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function SidebarContent({
  selectedKey,
  collapsed,
  onToggleCollapsed,
  onNavigate,
  health,
  showHead = true,
}: {
  selectedKey: PageKey;
  collapsed: boolean;
  onToggleCollapsed?: () => void;
  onNavigate: (key: PageKey) => void;
  health?: HealthSummary | null;
  showHead?: boolean;
}) {
  const online = health?.status === "ok";
  return (
    <>
      {showHead && (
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
          {onToggleCollapsed && (
            <div className="sidebar-head-actions">
              <button
                type="button"
                className="sidebar-icon-button sidebar-collapse"
                onClick={onToggleCollapsed}
                title={collapsed ? "展开侧栏" : "收起侧栏"}
                aria-label={collapsed ? "展开侧栏" : "收起侧栏"}
                aria-expanded={!collapsed}
              >
                <CollapseGlyph collapsed={collapsed} />
              </button>
            </div>
          )}
        </div>
      )}

      <div className="sidebar-nav-scroll">
        <nav className="sidebar-nav" aria-label="主导航">
          {NAV_GROUPS.map((group) => (
            <div className="sidebar-nav-group" key={group.title}>
              <div className="sidebar-section-label">{group.title}</div>
              {group.items.map((item) => (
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
                    <strong>
                      {item.label}
                      {item.badge && <span className="sidebar-nav-badge">{item.badge}</span>}
                    </strong>
                    <span>{item.hint}</span>
                  </span>
                </button>
              ))}
            </div>
          ))}
        </nav>
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-runtime" aria-label="运行环境状态">
          <span
            className={online ? "runtime-dot is-online" : "runtime-dot"}
            aria-hidden="true"
          />
          <span>{online ? "服务运行中" : "服务未连接"}</span>
          <span className="sidebar-runtime-meta">
            {online
              ? health?.database === "ok"
                ? `v${health.version}`
                : "数据库异常"
              : "未连接"}
          </span>
        </div>
      </div>
    </>
  );
}

/**
 * 全站工作台外壳。
 *
 * 桌面端使用可收起的固定侧栏；窄屏时侧栏进入抽屉，不在内容左侧继续占用宽度。
 * 主题、用户菜单和运行状态都在顶栏，保证侧栏收起后关键入口仍然可达。
 */
export function AppLayout({
  active,
  context,
  repositories,
  repositoryId,
  allowAllRepositories = false,
  onSelectRepository,
  onNavigate,
  onBack,
  health,
  themeMode,
  onToggleTheme,
  collapsed: controlledCollapsed,
  onToggleCollapsed,
  preferencesNotice,
  demoMode = false,
  onToggleDemo,
  user,
  onSignOut,
  children,
}: AppLayoutProps) {
  const selectedKey = navKeyOf(active);
  const [internalCollapsed, setInternalCollapsed] = useState(() => {
    if (typeof window === "undefined") return false;
    return window.localStorage.getItem("jit-sidebar-collapsed") === "true";
  });
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [topbarHidden, setTopbarHidden] = useState(false);
  const topbarRef = useRef<HTMLElement | null>(null);
  const collapsed = controlledCollapsed ?? internalCollapsed;

  useEffect(() => {
    if (typeof window === "undefined") return;
    let lastY = Math.max(0, window.scrollY);
    let frame = 0;

    const update = () => {
      frame = 0;
      const y = Math.max(0, window.scrollY);
      const delta = y - lastY;
      if (y <= 24) {
        setTopbarHidden(false);
      } else if (
        delta > 8 &&
        !topbarRef.current?.contains(document.activeElement)
      ) {
        setTopbarHidden(true);
      } else if (delta < -8) {
        setTopbarHidden(false);
      }
      lastY = y;
    };

    const onScroll = () => {
      if (frame !== 0) return;
      frame =
        typeof window.requestAnimationFrame === "function"
          ? window.requestAnimationFrame(update)
          : window.setTimeout(update, 16);
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame !== 0) {
        if (typeof window.cancelAnimationFrame === "function") {
          window.cancelAnimationFrame(frame);
        } else {
          window.clearTimeout(frame);
        }
      }
    };
  }, []);

  useEffect(() => {
    setTopbarHidden(false);
  }, [active]);

  useEffect(() => {
    if (controlledCollapsed !== undefined) return;
    window.localStorage.setItem("jit-sidebar-collapsed", String(internalCollapsed));
  }, [controlledCollapsed, internalCollapsed]);

  const toggleCollapsed = () => {
    const next = !collapsed;
    if (onToggleCollapsed) onToggleCollapsed(next);
    if (controlledCollapsed === undefined) setInternalCollapsed(next);
  };

  const navigate = (key: PageKey) => {
    setMobileNavOpen(false);
    onNavigate(key);
  };

  const userMenu = onSignOut
    ? {
        items: [
          {
            key: "identity",
            label: `${user?.display_name || user?.username || "评审用户"} · ${
              user?.username ?? "已登录"
            }`,
            disabled: true,
          },
          { type: "divider" as const },
          {
            key: "logout",
            label: "退出登录",
            onClick: onSignOut,
          },
        ],
      }
    : undefined;

  const userTrigger = (
    <>
      <span className="user-menu-avatar" aria-hidden="true">
        {(user?.display_name || user?.username || "评").slice(0, 1)}
      </span>
      <span className="user-menu-copy">
        <strong>{user ? user.display_name || user.username : "本地演示环境"}</strong>
        <span>{user ? user.username : "未启用登录"}</span>
      </span>
    </>
  );

  return (
    <div className={collapsed ? "app-shell is-collapsed" : "app-shell"}>
      <aside className={collapsed ? "app-sidebar is-collapsed" : "app-sidebar"}>
        <SidebarContent
          selectedKey={selectedKey}
          collapsed={collapsed}
          onToggleCollapsed={toggleCollapsed}
          onNavigate={navigate}
          health={health}
        />
      </aside>

      <Drawer
        placement="left"
        width={286}
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        className="mobile-nav-drawer"
        title="工作台导航"
      >
        <SidebarContent
          selectedKey={selectedKey}
          collapsed={false}
          onNavigate={navigate}
          health={health}
          showHead={false}
        />
      </Drawer>

      <div className="app-main">
        <header
          ref={topbarRef}
          className={topbarHidden ? "app-topbar is-hidden" : "app-topbar"}
          aria-hidden={topbarHidden || undefined}
          inert={topbarHidden || undefined}
        >
          <div className="app-topbar-left">
            <button
              type="button"
              className="topbar-menu-button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="打开导航菜单"
            >
              <svg viewBox="0 0 20 20" aria-hidden="true">
                <path d="M3 5h14M3 10h14M3 15h14" />
              </svg>
            </button>
            {onBack && (
              <button
                type="button"
                className="topbar-back-button"
                onClick={onBack}
                title="返回上一级"
                aria-label="返回上一级页面"
              >
                <svg viewBox="0 0 20 20" aria-hidden="true">
                  <path d="m12.5 4.5-5.5 5.5 5.5 5.5M7.5 10h9" />
                </svg>
              </button>
            )}
            <div className="app-breadcrumbs">
              <span>JIT Workspace</span>
              <span className="breadcrumb-separator">/</span>
              <strong>{PAGE_LABELS[active]}</strong>
            </div>
          </div>

          <div className="app-topbar-tail">
            {preferencesNotice && (
              <span className="topbar-context-pill" title={preferencesNotice}>
                {preferencesNotice}
              </span>
            )}
            {onSelectRepository && repositories && repositories.length > 0 ? (
              <Select<number>
                className="topbar-repo-select"
                size="small"
                showSearch
                optionFilterProp="label"
                popupMatchSelectWidth={false}
                value={
                  repositoryId ?? (allowAllRepositories ? 0 : undefined)
                }
                placeholder="选择仓库"
                aria-label="全局仓库选择"
                onChange={(value) =>
                  onSelectRepository(value === 0 ? null : value)
                }
                options={[
                  ...(allowAllRepositories
                    ? [{ value: 0, label: "全部仓库" }]
                    : []),
                  ...repositories,
                ]}
              />
            ) : (
              <span className="topbar-context-pill">{context ?? "未选择仓库"}</span>
            )}
            {onToggleDemo && (
              <button
                type="button"
                className={
                  demoMode
                    ? "topbar-demo-button is-active"
                    : "topbar-demo-button"
                }
                aria-pressed={demoMode}
                aria-label={demoMode ? "关闭演示模式" : "开启演示模式"}
                onClick={onToggleDemo}
              >
                {demoMode ? "演示数据" : "演示模式"}
              </button>
            )}
            <button
              type="button"
              className="topbar-icon-button"
              onClick={onToggleTheme}
              title={themeMode === "dark" ? "切换到浅色模式" : "切换到深色模式"}
              aria-label={themeMode === "dark" ? "切换到浅色模式" : "切换到深色模式"}
            >
              <ThemeGlyph mode={themeMode} />
            </button>
            {userMenu ? (
              <Dropdown menu={userMenu} trigger={["click"]} placement="bottomRight">
                <button
                  type="button"
                  className="user-menu-trigger"
                  aria-label="用户菜单"
                >
                  {userTrigger}
                </button>
              </Dropdown>
            ) : (
              <span className="user-menu-trigger">{userTrigger}</span>
            )}
          </div>
        </header>

        {demoMode && (
          <div className="demo-mode-banner" role="status">
            演示模式：训练、评估、预测和模型管理正在展示前端样例数据，不代表真实模型结果。
          </div>
        )}

        <main className="app-content">
          <div className="app-content-inner">
            <WorkflowGuide active={active} onNavigate={navigate} />
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
