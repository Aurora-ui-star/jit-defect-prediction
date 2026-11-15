import { App as AntApp, ConfigProvider, Skeleton } from "antd";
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
import { useRepositories } from "./state/repositories";
import { createAntdTheme } from "./theme/antdTheme";
import { formatRepositoryLabel } from "./utils/repositoryLabel";

// 业务页面全部按需加载；首屏只包含登录页、工作台外壳和当前页面。
const RepositoryListPage = lazy(() =>
  import("./pages/RepositoryListPage").then((module) => ({
    default: module.RepositoryListPage,
  })),
);
const RiskListPage = lazy(() =>
  import("./pages/RiskListPage").then((module) => ({
    default: module.RiskListPage,
  })),
);
const CommitDetailPage = lazy(() =>
  import("./pages/CommitDetailPage").then((module) => ({
    default: module.CommitDetailPage,
  })),
);
const Dashboard = lazy(() =>
  import("./pages/DashboardPage").then((module) => ({
    default: module.DashboardPage,
  })),
);
const DatasetPage = lazy(() =>
  import("./pages/DatasetPage").then((module) => ({
    default: module.DatasetPage,
  })),
);
const TrainingPage = lazy(() =>
  import("./pages/TrainingPage").then((module) => ({
    default: module.TrainingPage,
  })),
);
const ModelManagementPage = lazy(() =>
  import("./pages/ModelManagementPage").then((module) => ({
    default: module.ModelManagementPage,
  })),
);
const GridCheckPage = lazy(() =>
  import("./pages/GridCheckPage").then((module) => ({
    default: module.GridCheckPage,
  })),
);
const DebugPage = lazy(() =>
  import("./pages/DebugPage").then((module) => ({ default: module.DebugPage })),
);
const EvaluationPage = lazy(() =>
  import("./pages/EvaluationPage").then((module) => ({
    default: module.EvaluationPage,
  })),
);
const PredictPage = lazy(() =>
  import("./pages/PredictPage").then((module) => ({
    default: module.PredictPage,
  })),
);

/** 顶栏返回按钮的页面层级；根页面不显示返回入口。 */
const PARENT_VIEW: Partial<Record<ConsoleView, ConsoleView>> = {
  detail: "risks",
  risks: "repositories",
  datasets: "repositories",
  dashboard: "risks",
  training: "datasets",
  evaluation: "training",
  models: "evaluation",
  predict: "models",
  gridcheck: "repositories",
  debug: "repositories",
};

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
  const needsAuth = authEnabled && authReady && user === null;
  const repositoriesEnabled = !authEnabled || (authReady && user !== null);
  const repositoryStore = useRepositories({
    autoSelect: false,
    enabled: repositoriesEnabled,
  });
  const repositoryOptions = repositoryStore.items.map((repository) => ({
    value: repository.id,
    label: formatRepositoryLabel(repository),
  }));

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

  const handleLogin = async (payload: {
    username: string;
    password: string;
  }) => {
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

  return (
    <ConfigProvider
      locale={zhCN}
      theme={createAntdTheme(preferences.themeMode)}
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
            context={
              state.repo !== null
                ? (repositoryOptions.find((item) => item.value === state.repo)?.label ??
                  "已选仓库")
                : null
            }
            repositories={repositoryOptions}
            repositoryId={state.repo}
            allowAllRepositories={state.view === "models" || state.view === "repositories"}
            onSelectRepository={(repositoryId) =>
              writeConsoleState({ repo: repositoryId })
            }
            health={health}
            onNavigate={(key) => goTo({ view: key as ConsoleView })}
            onBack={
              PARENT_VIEW[state.view]
                ? () => goTo({ view: PARENT_VIEW[state.view] as ConsoleView })
                : undefined
            }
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
            onToggleDemo={() => writeConsoleState({ demo: !state.demo })}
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
