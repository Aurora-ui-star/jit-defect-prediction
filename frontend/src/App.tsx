import {
  App as AntApp,
  ConfigProvider,
  Skeleton,
  theme as antdTheme,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import { Suspense, lazy, useEffect, useState } from "react";

import {
  UNAUTHORIZED_EVENT,
  clearToken,
  fetchMe,
  isAuthEnabled,
  login as loginRequest,
  readToken,
  register as registerRequest,
  saveToken,
} from "./api/auth";
import type { AuthUser } from "./api/auth";
import { apiGet } from "./api/client";
import { AppLayout } from "./components/AppLayout";
import type { HealthSummary } from "./components/AppLayout";
import { PAGE_LABELS } from "./components/pageLabels";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import { CommitDetailPage } from "./pages/CommitDetailPage";
import { DatasetPage } from "./pages/DatasetPage";
import { DebugPage } from "./pages/DebugPage";
import { GridCheckPage } from "./pages/GridCheckPage";
import { ModelManagementPage } from "./pages/ModelManagementPage";
import { RepositoryListPage } from "./pages/RepositoryListPage";
import { RiskListPage } from "./pages/RiskListPage";
import { TrainingPage } from "./pages/TrainingPage";
import { EvaluationPage, PredictPage } from "./pages/ConsolePlaceholders";
import { goTo, useConsoleState } from "./state/consoleState";
import type { ConsoleView } from "./state/consoleState";
import {
  BORDER,
  BRAND,
  CARD_BG,
  CARD_PADDING,
  CARD_RADIUS,
  CELL_PADDING_BLOCK,
  DIVIDER,
  FONT_STACK,
  FS,
  RADIUS,
  SURFACE,
  TEXT,
  TEXT_MUTED,
  TEXT_SECONDARY,
} from "./theme/tokens";

// 看板依赖 ECharts（约 940 kB），而多数访问先落在仓库管理页。
// 拆成独立 chunk 按需加载，避免首屏为一张图表付出整包体积。
const Dashboard = lazy(() =>
  import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })),
);

export default function App() {
  const state = useConsoleState();
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [themeMode, setThemeMode] = useState<"light" | "dark">(() => {
    if (typeof window === "undefined") return "light";
    return window.localStorage.getItem("jit-theme") === "dark" ? "dark" : "light";
  });

  // 登录开关关闭时始终视为「无需登录」，不请求 /auth/me，也不做任何拦截。
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authScreen, setAuthScreen] = useState<"login" | "register">("login");
  const authEnabled = isAuthEnabled();
  const [authReady, setAuthReady] = useState(!authEnabled);

  useEffect(() => {
    apiGet<HealthSummary & { app: string }>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  // 启动时校验令牌：有令牌就换用户信息，没有或失效就回到登录页。
  // 被拦下的目标视图就在 URL 里，登录成功后无需额外记录——地址栏没被清掉，
  // 渲染出来就是原目标页。这一点是状态搬进 URL 后顺带简化的。
  useEffect(() => {
    if (!authEnabled) return;
    if (!readToken()) {
      setAuthReady(true);
      return;
    }
    fetchMe()
      .then((me) => setUser(me))
      .catch(() => clearToken())
      .finally(() => setAuthReady(true));
  }, [authEnabled]);

  // 任意接口返回 401 时，客户端层会广播；这里统一清用户并回登录页。
  useEffect(() => {
    if (!authEnabled) return;
    const onUnauthorized = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [authEnabled]);

  useEffect(() => {
    document.title = `${PAGE_LABELS[state.view]} · 即时软件缺陷预测`;
  }, [state.view]);

  useEffect(() => {
    document.documentElement.dataset.theme = themeMode;
    document.documentElement.style.colorScheme = themeMode;
    window.localStorage.setItem("jit-theme", themeMode);
  }, [themeMode]);

  const handleLogin = async (payload: { username: string; password: string }) => {
    const session = await loginRequest(payload);
    saveToken(session.token);
    setUser(session.user);
  };

  const handleRegister = async (payload: {
    username: string;
    password: string;
    display_name: string;
  }) => {
    const session = await registerRequest(payload);
    saveToken(session.token);
    setUser(session.user);
  };

  const handleSignOut = () => {
    clearToken();
    setUser(null);
    goTo({ view: "repositories" });
  };

  // 登录开关开启且未拿到用户时，只渲染登录/注册页——不渲染外壳，
  // 避免用户看见一个「什么都点不动」的空控制台。
  const needsAuth = authEnabled && authReady && user === null;

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm:
          themeMode === "dark" ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
        token: {
          colorPrimary: BRAND,
          colorText: themeMode === "dark" ? "#eef3fc" : TEXT,
          colorTextSecondary: themeMode === "dark" ? "#a7b4c8" : TEXT_SECONDARY,
          colorBorder: themeMode === "dark" ? "#223047" : BORDER,
          colorBgContainer: themeMode === "dark" ? "#111a2b" : CARD_BG,
          colorBgLayout: themeMode === "dark" ? "#0b1220" : SURFACE,
          // 与 CSS 变量同一套刻度：之前这里写 10 / 18 / 15，
          // 而 CSS 是 8 / 16 / 14，antd 组件比原生元素大一圈
          borderRadius: RADIUS.md,
          borderRadiusLG: CARD_RADIUS,
          fontSize: FS.md,
          fontFamily: FONT_STACK,
          // 卡片与表格的分隔靠描边而非阴影，与「无阴影」的设计口径一致
          boxShadow: "none",
          boxShadowSecondary:
            "0 8px 24px rgba(16, 17, 20, 0.08), 0 2px 6px rgba(16, 17, 20, 0.04)",
        },
        components: {
          Table: {
            headerBg: themeMode === "dark" ? "#0f1828" : "transparent",
            headerColor: themeMode === "dark" ? "#8d9bb2" : TEXT_MUTED,
            rowHoverBg: themeMode === "dark" ? "#162238" : "rgba(255, 255, 255, 0.82)",
            borderColor: themeMode === "dark" ? "#1c283b" : DIVIDER,
            cellPaddingBlock: CELL_PADDING_BLOCK,
          },
          Card: {
            colorBgContainer: themeMode === "dark" ? "#111a2b" : CARD_BG,
            borderRadiusLG: CARD_RADIUS,
            paddingLG: CARD_PADDING,
          },
          Button: { primaryShadow: "0 1px 2px rgba(37, 99, 235, 0.24)" },
        },
      }}
    >
      <AntApp>
        {needsAuth ? (
          authScreen === "login" ? (
            <LoginPage
              onLogin={handleLogin}
              onSwitchToRegister={() => setAuthScreen("register")}
            />
          ) : (
            <RegisterPage
              onRegister={handleRegister}
              onSwitchToLogin={() => setAuthScreen("login")}
            />
          )
        ) : (
          <AppLayout
            active={state.view}
            context={state.repo !== null ? `仓库 #${state.repo}` : null}
            health={health}
            onNavigate={(key) => goTo({ view: key as ConsoleView })}
            themeMode={themeMode}
            onToggleTheme={() =>
              setThemeMode((value) => (value === "dark" ? "light" : "dark"))
            }
            user={user}
            onSignOut={authEnabled ? handleSignOut : undefined}
          >
            <ConsoleBody view={state.view} />
            {health && health.database !== "ok" && (
              <p className="form-hint">后端数据库状态：{health.database}</p>
            )}
          </AppLayout>
        )}
      </AntApp>
    </ConfigProvider>
  );
}

/**
 * 视图 → 页面组件。
 *
 * 改造前这里是一串 `if (key === "...")` 特例分支，每加一个页面就要多一个分支、
 * 而且分支之间要靠手写 `setRepositoryId(null)` 之类维持一致。现在页面自己从
 * 控制台状态读所需参数，这里只剩一张映射表。
 */
function ConsoleBody({ view }: { view: ConsoleView }) {
  switch (view) {
    case "repositories":
      return <RepositoryListPage />;
    case "risks":
      return <RiskListPage />;
    case "detail":
      return <CommitDetailPage />;
    case "dashboard":
      return (
        <Suspense fallback={<Skeleton active paragraph={{ rows: 8 }} />}>
          <Dashboard />
        </Suspense>
      );
    case "datasets":
      return <DatasetPage />;
    case "training":
      return <TrainingPage />;
    case "models":
      return <ModelManagementPage />;
    case "evaluation":
      return <EvaluationPage />;
    case "predict":
      return <PredictPage />;
    case "gridcheck":
      return <GridCheckPage />;
    case "debug":
      return <DebugPage />;
    default:
      return null;
  }
}
