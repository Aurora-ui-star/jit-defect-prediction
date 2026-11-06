import {
  App as AntApp,
  ConfigProvider,
  Skeleton,
  theme as antdTheme,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import { Suspense, lazy, useEffect, useRef, useState } from "react";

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
import {
  DEFAULT_CONSOLE_STATE,
  goTo,
  useConsoleState,
  writeConsoleState,
} from "./state/consoleState";
import type { ConsoleView } from "./state/consoleState";
import { useConsolePreferences } from "./state/preferences";
import {
  BORDER,
  BRAND,
  CARD_BG,
  CARD_RADIUS,
  DIVIDER,
  FONT_STACK,
  SURFACE,
  TEXT,
  TEXT_MUTED,
  TEXT_SECONDARY,
} from "./theme/tokens";

// 业务页面全部按需加载；首屏只包含登录页、工作台外壳和当前页面。
const RepositoryListPage = lazy(() =>
  import("./pages/RepositoryListPage").then((module) => ({
    default: module.RepositoryListPage,
  })),
);
const RiskListPage = lazy(() =>
  import("./pages/RiskListPage").then((module) => ({ default: module.RiskListPage })),
);
const CommitDetailPage = lazy(() =>
  import("./pages/CommitDetailPage").then((module) => ({
    default: module.CommitDetailPage,
  })),
);
const Dashboard = lazy(() =>
  import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })),
);
const DatasetPage = lazy(() =>
  import("./pages/DatasetPage").then((module) => ({ default: module.DatasetPage })),
);
const TrainingPage = lazy(() =>
  import("./pages/TrainingPage").then((module) => ({ default: module.TrainingPage })),
);
const ModelManagementPage = lazy(() =>
  import("./pages/ModelManagementPage").then((module) => ({
    default: module.ModelManagementPage,
  })),
);
const GridCheckPage = lazy(() =>
  import("./pages/GridCheckPage").then((module) => ({ default: module.GridCheckPage })),
);
const DebugPage = lazy(() =>
  import("./pages/DebugPage").then((module) => ({ default: module.DebugPage })),
);
const EvaluationPage = lazy(() =>
  import("./pages/ConsolePlaceholders").then((module) => ({
    default: module.EvaluationPage,
  })),
);
const PredictPage = lazy(() =>
  import("./pages/ConsolePlaceholders").then((module) => ({
    default: module.PredictPage,
  })),
);

export default function App() {
  const state = useConsoleState();
  const [health, setHealth] = useState<HealthSummary | null>(null);

  // 登录开关关闭时始终视为「无需登录」，不请求 /auth/me，也不做任何拦截。
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authScreen, setAuthScreen] = useState<"login" | "register">("login");
  const authEnabled = isAuthEnabled();
  const [authReady, setAuthReady] = useState(!authEnabled);
  const preferences = useConsolePreferences({
    enabled: authEnabled && user !== null,
  });
  const {
    ready: preferencesReady,
    lastRepositoryId,
    rememberRepository,
  } = preferences;
  const restoredPreferenceRef = useRef(false);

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

  // URL 里没有显式仓库时，恢复上一次使用的仓库；显式链接永远优先。
  useEffect(() => {
    if (!preferencesReady || restoredPreferenceRef.current) return;
    restoredPreferenceRef.current = true;
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    if (params.has("repo")) return;
    if (lastRepositoryId !== null) {
      writeConsoleState({ repo: lastRepositoryId }, "replace");
    }
  }, [preferencesReady, lastRepositoryId]);

  useEffect(() => {
    if (preferencesReady && state.repo !== null) {
      rememberRepository(state.repo);
    }
  }, [preferencesReady, rememberRepository, state.repo]);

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
    rememberRepository(null);
    writeConsoleState(DEFAULT_CONSOLE_STATE, "push");
  };

  // 登录开关开启且未拿到用户时，只渲染登录/注册页——不渲染外壳，
  // 避免用户看见一个「什么都点不动」的空控制台。
  const needsAuth = authEnabled && authReady && user === null;

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm:
          preferences.themeMode === "dark"
            ? antdTheme.darkAlgorithm
            : antdTheme.defaultAlgorithm,
        token: {
          colorPrimary: BRAND,
          colorText: preferences.themeMode === "dark" ? "#eef3fc" : TEXT,
          colorTextSecondary:
            preferences.themeMode === "dark" ? "#a7b4c8" : TEXT_SECONDARY,
          colorBorder: preferences.themeMode === "dark" ? "#223047" : BORDER,
          colorBgContainer:
            preferences.themeMode === "dark" ? "#111a2b" : CARD_BG,
          colorBgLayout: preferences.themeMode === "dark" ? "#0b1220" : SURFACE,
          borderRadius: 10,
          borderRadiusLG: CARD_RADIUS,
          fontSize: 14,
          fontSizeSM: 12,
          fontSizeLG: 16,
          lineHeight: 1.6,
          fontFamily: FONT_STACK,
          // 卡片与表格的分隔靠描边而非阴影，与「无阴影」的设计口径一致
          boxShadow: "none",
          boxShadowSecondary:
            "0 8px 24px rgba(16, 17, 20, 0.08), 0 2px 6px rgba(16, 17, 20, 0.04)",
        },
        components: {
          Table: {
            headerBg: preferences.themeMode === "dark" ? "#0f1828" : "transparent",
            headerColor: preferences.themeMode === "dark" ? "#8d9bb2" : TEXT_MUTED,
            rowHoverBg:
              preferences.themeMode === "dark"
                ? "#162238"
                : "rgba(255, 255, 255, 0.82)",
            borderColor: preferences.themeMode === "dark" ? "#1c283b" : DIVIDER,
            cellPaddingBlock: 11,
            cellFontSize: 13,
          },
          Card: {
            colorBgContainer: preferences.themeMode === "dark" ? "#111a2b" : CARD_BG,
            borderRadiusLG: CARD_RADIUS,
            paddingLG: 22,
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
            themeMode={preferences.themeMode}
            onToggleTheme={() =>
              preferences.setThemeMode(
                preferences.themeMode === "dark" ? "light" : "dark",
              )
            }
            collapsed={preferences.sidebarCollapsed}
            onToggleCollapsed={preferences.setSidebarCollapsed}
            preferencesNotice={
              authEnabled && preferences.settingsUnavailable
                ? "偏好仅保存在本机"
                : null
            }
            demoMode={state.demo}
            onToggleDemo={() =>
              writeConsoleState({ demo: !state.demo })
            }
            user={user}
            onSignOut={authEnabled ? handleSignOut : undefined}
          >
            <Suspense
              fallback={
                <div className="page-loading-skeleton" aria-label="页面加载中">
                  <Skeleton active paragraph={{ rows: 8 }} />
                </div>
              }
            >
              <ConsoleBody view={state.view} />
            </Suspense>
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
      return <Dashboard />;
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
