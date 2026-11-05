import {
  App as AntApp,
  ConfigProvider,
  Skeleton,
  theme as antdTheme,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import { Suspense, lazy, useCallback, useEffect, useState } from "react";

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
import { PAGE_LABELS } from "./components/pageLabels";
import type { HealthSummary, PageKey, ThemeMode } from "./components/AppLayout";
import { CommitDetailPage } from "./pages/CommitDetailPage";
import { DatasetPage } from "./pages/DatasetPage";
import { EvaluationPage, PredictPage } from "./pages/ConsolePlaceholders";
import { ModelManagementPage } from "./pages/ModelManagementPage";
import { TrainingPage } from "./pages/TrainingPage";
import { DebugPage } from "./pages/DebugPage";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import { RepositoryListPage } from "./pages/RepositoryListPage";
import { RiskListPage } from "./pages/RiskListPage";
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

// 看板依赖 ECharts（约 940 kB），而多数访问先落在仓库管理页。
// 拆成独立 chunk 按需加载，避免首屏为一张图表付出整包体积。
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })),
);

function currentParams(): URLSearchParams {
  return new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
}

/** 从 URL 取仓库 ID；缺失或非法时返回 null。 */
function initialRepositoryId(): number | null {
  const parsed = Number(currentParams().get("repoId"));
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

/** 从 URL 取提交哈希，便于直接分享详情链接。 */
function initialCommitHash(): string | null {
  const raw = currentParams().get("commit");
  return raw && raw.trim() ? raw.trim() : null;
}

/** URL 的 view 参数 → 页面标识；不在表内的返回 null。 */
const VIEW_TO_PAGE: Record<string, PageKey> = {
  dashboard: "dashboard",
  debug: "debug",
  datasets: "datasets",
  training: "training",
  evaluation: "evaluation",
  models: "models",
  predict: "predict",
};

/** 页面标识 → URL 的 view 参数；仓库管理与风险提交靠 repoId/commit 推断，不占 view。 */
const PAGE_TO_VIEW: Partial<Record<PageKey, string>> = {
  dashboard: "dashboard",
  debug: "debug",
  datasets: "datasets",
  training: "training",
  evaluation: "evaluation",
  models: "models",
  predict: "predict",
};

/** 从 URL 取当前页签。 */
function initialPage(): PageKey {
  if (initialCommitHash()) return "detail";
  const view = currentParams().get("view");
  if (view && VIEW_TO_PAGE[view]) return VIEW_TO_PAGE[view];
  if (initialRepositoryId() !== null) return "risks";
  return "repositories";
}

/** 把视图写回地址栏，刷新或分享链接时能回到同一视图。 */
function syncUrl(
  page: PageKey,
  repositoryId: number | null,
  commitHash: string | null,
  mode: "push" | "replace" = "replace",
): void {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams();
  const view = PAGE_TO_VIEW[page];
  if (view) params.set("view", view);
  if (repositoryId !== null) params.set("repoId", String(repositoryId));
  if (commitHash) params.set("commit", commitHash);
  const search = params.toString();
  const url = search ? `${window.location.pathname}?${search}` : window.location.pathname;
  if (mode === "push") {
    window.history.pushState(null, "", url);
  } else {
    window.history.replaceState(null, "", url);
  }
}

export default function App() {
  const [page, setPage] = useState<PageKey>(initialPage);
  const [repositoryId, setRepositoryId] = useState<number | null>(initialRepositoryId);
  const [selectedCommit, setSelectedCommit] = useState<string | null>(initialCommitHash);
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [themeMode, setThemeMode] = useState<ThemeMode>(() => {
    if (typeof window === "undefined") return "light";
    return window.localStorage.getItem("jit-theme") === "dark" ? "dark" : "light";
  });

  // 登录开关关闭时始终视为「无需登录」，不请求 /auth/me，也不做任何拦截。
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authScreen, setAuthScreen] = useState<"login" | "register">("login");
  const authEnabled = isAuthEnabled();
  const [authReady, setAuthReady] = useState(!authEnabled);
  /** 被守卫拦下来的目标视图，登录成功后回到这里 */
  const [redirectTo, setRedirectTo] = useState<{
    page: PageKey;
    repositoryId: number | null;
    commitHash: string | null;
  } | null>(null);

  useEffect(() => {
    apiGet<HealthSummary & { app: string }>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  // 启动时校验令牌：有令牌就换用户信息，没有或失效就回到登录页。
  useEffect(() => {
    if (!authEnabled) return;
    if (!readToken()) {
      setRedirectTo({ page, repositoryId, commitHash: selectedCommit });
      setAuthReady(true);
      return;
    }
    fetchMe()
      .then((me) => setUser(me))
      .catch(() => {
        clearToken();
        setRedirectTo({ page, repositoryId, commitHash: selectedCommit });
      })
      .finally(() => setAuthReady(true));
    // 只在首次挂载时校验；后续页面切换不需要重新拉用户
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 任意接口返回 401 时，客户端层会广播；这里统一清用户并回登录页。
  useEffect(() => {
    // 在 effect 内读取开关，而不是引用外部变量：既避免把开关塞进依赖数组，
    // 又保证测试里 stubEnv 后重新挂载能拿到新值。
    if (!isAuthEnabled()) return;
    const onUnauthorized = () => {
      setUser(null);
      setRedirectTo({ page, repositoryId, commitHash: selectedCommit });
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [page, repositoryId, selectedCommit]);

  // 浏览器前进/后退应回到对应视图。此前一律 replaceState，地址栏虽正确，
  // 但浏览器历史里没有独立页面，用户按返回键会直接离开应用。
  useEffect(() => {
    const onPopState = () => {
      setPage(initialPage());
      setRepositoryId(initialRepositoryId());
      setSelectedCommit(initialCommitHash());
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    document.title = `${PAGE_LABELS[page]} · 即时软件缺陷预测`;
  }, [page]);

  useEffect(() => {
    document.documentElement.dataset.theme = themeMode;
    document.documentElement.style.colorScheme = themeMode;
    window.localStorage.setItem("jit-theme", themeMode);
  }, [themeMode]);

  /** 登录成功后进入：有被拦下的目标就回目标，否则回默认首页。 */
  const enterAfterAuth = useCallback((nextUser: AuthUser) => {
    setUser(nextUser);
    const target = redirectTo;
    setRedirectTo(null);
    if (target) {
      setPage(target.page);
      setRepositoryId(target.repositoryId);
      setSelectedCommit(target.commitHash);
      syncUrl(target.page, target.repositoryId, target.commitHash, "replace");
    }
  }, [redirectTo]);

  const handleLogin = async (payload: { username: string; password: string }) => {
    const session = await loginRequest(payload);
    saveToken(session.token);
    enterAfterAuth(session.user);
  };

  const handleRegister = async (payload: {
    username: string;
    password: string;
    display_name: string;
  }) => {
    const session = await registerRequest(payload);
    saveToken(session.token);
    enterAfterAuth(session.user);
  };

  const handleSignOut = () => {
    clearToken();
    setUser(null);
    setRedirectTo({ page: "repositories", repositoryId: null, commitHash: null });
  };

  const navigate = (key: PageKey) => {
    if (key === "repositories") {
      setRepositoryId(null);
      setSelectedCommit(null);
      setPage("repositories");
      syncUrl("repositories", null, null, "push");
      return;
    }
    if (key === "dashboard") {
      setSelectedCommit(null);
      setPage("dashboard");
      syncUrl("dashboard", repositoryId, null, "push");
      return;
    }
    // 风险提交：仓库由该页自己的筛选栏选择，这里不再以「没选仓库」为由拒绝进入。
    // 原先直接退回仓库管理页，导致从仓库管理点导航像「点了没反应」。
    setSelectedCommit(null);
    setPage(key);
    syncUrl(key, repositoryId, null, "push");
  };

  const openRiskList = (id: number) => {
    setRepositoryId(id);
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", id, null, "push");
  };

  /** 仅切换看板正在看的仓库，不离开当前页 */
  const selectRepository = (id: number) => {
    setRepositoryId(id);
    syncUrl(page, id, null, "replace");
  };

  const openDetail = (hash: string) => {
    setSelectedCommit(hash);
    setPage("detail");
    syncUrl("detail", repositoryId, hash, "push");
  };

  const backToRiskList = () => {
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", repositoryId, null, "push");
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
          borderRadius: 10,
          borderRadiusLG: CARD_RADIUS,
          fontSize: 15,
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
            cellPaddingBlock: 13,
          },
          Card: {
            colorBgContainer: themeMode === "dark" ? "#111a2b" : CARD_BG,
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
            <LoginPage onLogin={handleLogin} onSwitchToRegister={() => setAuthScreen("register")} />
          ) : (
            <RegisterPage
              onRegister={handleRegister}
              onSwitchToLogin={() => setAuthScreen("login")}
            />
          )
        ) : (
          <AppLayout
            active={page}
            context={repositoryId !== null ? `仓库 #${repositoryId}` : null}
            health={health}
            onNavigate={navigate}
            themeMode={themeMode}
            onToggleTheme={() =>
              setThemeMode((value) => (value === "dark" ? "light" : "dark"))
            }
            user={user}
            onSignOut={authEnabled ? handleSignOut : undefined}
          >
            {page === "repositories" && <RepositoryListPage onOpenRiskList={openRiskList} />}

            {page === "risks" && (
              <RiskListPage
                initialRepositoryId={repositoryId}
                onRepositoryChange={selectRepository}
                onSelectCommit={openDetail}
              />
            )}

            {page === "detail" && selectedCommit !== null && (
              <CommitDetailPage commitHash={selectedCommit} onBack={backToRiskList} />
            )}

            {page === "dashboard" && (
              <Suspense fallback={<Skeleton active paragraph={{ rows: 8 }} />}>
                <DashboardPage
                  repositoryId={repositoryId}
                  onSelectRepository={selectRepository}
                />
              </Suspense>
            )}

            {page === "datasets" && <DatasetPage />}
            {page === "training" && <TrainingPage />}
            {page === "evaluation" && <EvaluationPage />}
            {page === "models" && <ModelManagementPage onGoTraining={() => navigate("training")} />}
            {page === "predict" && <PredictPage />}

            {page === "debug" && <DebugPage initialRepositoryId={repositoryId} />}

            {health && health.database !== "ok" && (
              <p className="form-hint">后端数据库状态：{health.database}</p>
            )}
          </AppLayout>
        )}
      </AntApp>
    </ConfigProvider>
  );
}
