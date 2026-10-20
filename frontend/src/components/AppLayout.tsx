import { Avatar, Dropdown, Layout, Menu } from "antd";
import type { MenuProps } from "antd";
import type { ReactNode } from "react";

import { BRAND } from "../theme/tokens";

const { Header, Content } = Layout;

/** 页面标识：与 App 的视图枚举保持一致 */
export type PageKey = "repositories" | "risks" | "detail" | "dashboard";

interface AppLayoutProps {
  active: PageKey;
  /** 顶栏右侧显示的仓库/提交上下文，如「acme/payment-service」 */
  context?: string | null;
  onNavigate: (key: PageKey) => void;
  children: ReactNode;
}

/** 顶栏导航项。Figma 顺序：仓库管理 / 风险提交 / 趋势看板。 */
const NAV_ITEMS: Array<{ key: PageKey; label: string }> = [
  { key: "repositories", label: "仓库管理" },
  { key: "risks", label: "风险提交" },
  { key: "dashboard", label: "趋势看板" },
];

/**
 * 全站布局：深色顶栏 + 浅灰内容区。
 *
 * 对应 Figma 每个画框顶部的公共部分——左侧 JIT 方块 logo + 产品名，
 * 中间居中导航（当前项蓝色下划线），右侧用户菜单。
 */
export function AppLayout({ active, context, onNavigate, children }: AppLayoutProps) {
  // 详情页属于「风险提交」这一段流程，导航高亮落在风险提交上
  const selectedKey = active === "detail" ? "risks" : active;

  const menu: MenuProps["items"] = [
    { key: "context", label: context ?? "未选择仓库", disabled: true },
    { type: "divider" },
    { key: "logout", label: "退出登录", disabled: true },
  ];

  return (
    <Layout className="app-shell">
      <Header className="app-header">
        <div className="app-header-inner">
          <div className="app-brand">
            <span className="app-brand-mark">JIT</span>
            <span className="app-brand-name">代码缺陷预测</span>
          </div>

          <Menu
            mode="horizontal"
            selectedKeys={[selectedKey]}
            items={NAV_ITEMS.map((item) => ({ key: item.key, label: item.label }))}
            onClick={({ key }) => onNavigate(key as PageKey)}
            className="app-nav"
          />

          <Dropdown menu={{ items: menu }} placement="bottomRight">
            <button type="button" className="app-user">
              <Avatar size={28} style={{ background: BRAND, fontSize: 13 }}>
                林
              </Avatar>
              <span className="app-user-name">林晓 · 管理员</span>
            </button>
          </Dropdown>
        </div>
      </Header>

      <Content className="app-content">
        <div className="app-content-inner">{children}</div>
      </Content>
    </Layout>
  );
}
