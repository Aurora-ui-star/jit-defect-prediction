import { Dropdown } from "antd";
import type { MenuProps } from "antd";
import type { ReactNode } from "react";

import { BRAND } from "../theme/tokens";

/** 页面标识：与 App 的视图枚举保持一致（debug 为临时调试页，测试后删除） */
export type PageKey = "repositories" | "risks" | "detail" | "dashboard" | "debug";

interface AppLayoutProps {
  active: PageKey;
  /** 顶栏右侧显示的仓库/提交上下文，如「acme/payment-service」 */
  context?: string | null;
  onNavigate: (key: PageKey) => void;
  children: ReactNode;
}

/** 顶栏导航项顺序：仓库管理 / 风险提交 / 趋势看板。 */
const NAV_ITEMS: Array<{ key: PageKey; label: string }> = [
  { key: "repositories", label: "仓库管理" },
  { key: "risks", label: "风险提交" },
  { key: "dashboard", label: "趋势看板" },
];

/**
 * 全站布局：白色顶栏 + 白色内容区，卡片以浅灰区分层次。
 *
 * 导航不用 antd Menu——横向 Menu 的下划线样式与管理后台气质绑定，
 * 而这里要的是 app 那种「药丸标签」观感：默认透明，选中时浅蓝胶囊 + 主色文字。
 */
export function AppLayout({ active, context, onNavigate, children }: AppLayoutProps) {
  // 详情页属于「风险提交」这段流程，导航高亮落在风险提交上
  const selectedKey = active === "detail" ? "risks" : active;

  const menu: MenuProps["items"] = [
    { key: "context", label: context ?? "未选择仓库", disabled: true },
    { type: "divider" },
    { key: "logout", label: "退出登录", disabled: true },
  ];

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header-inner">
          <button
            type="button"
            className="app-brand"
            onClick={() => onNavigate("repositories")}
            title="返回仓库管理"
          >
            <span className="app-brand-mark">JIT</span>
            <span className="app-brand-text">
              <span className="app-brand-name">代码缺陷预测</span>
              <span className="app-brand-sub">缺陷引入风险评审</span>
            </span>
          </button>

          <nav className="app-nav" aria-label="主导航">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.key}
                type="button"
                className={item.key === selectedKey ? "app-nav-item is-active" : "app-nav-item"}
                aria-current={item.key === selectedKey ? "page" : undefined}
                onClick={() => onNavigate(item.key)}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <div className="app-header-tail">
            <Dropdown menu={{ items: menu }} placement="bottomRight" trigger={["click"]}>
              <button type="button" className="app-user">
                <span className="app-user-avatar" style={{ background: BRAND }}>
                  林
                </span>
                <span className="app-user-text">
                  <span className="app-user-name">林晓</span>
                  <span className="app-user-role">管理员</span>
                </span>
              </button>
            </Dropdown>
          </div>
        </div>
      </header>

      <main className="app-content">
        <div className="app-content-inner">{children}</div>
      </main>
    </div>
  );
}
