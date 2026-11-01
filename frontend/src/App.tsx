import {
  App as AntApp,
  ConfigProvider,
  Skeleton,
  theme as antdTheme,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import { Suspense, lazy, useEffect, useState } from "react";

import { apiGet } from "./api/client";
import { AppLayout } from "./components/AppLayout";
import type { HealthSummary, PageKey, ThemeMode } from "./components/AppLayout";
import { CommitDetailPage } from "./pages/CommitDetailPage";
import { DebugPage } from "./pages/DebugPage";
import { RepositoryListPage } from "./pages/RepositoryListPage";
import type { DrilldownFilter } from "./pages/RiskListPage";
import type { TrendGranularity } from "./api/types";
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

/**
 * 从 URL 取下钻筛选（趋势图点过来的模块/时段，或用户分享的链接）。
 *
 * 逐项校验而不是整段信任地址栏：`granularity=hourly` 这类非法值若原样
 * 传给后端会得到 400，用户看到的是「加载失败」而不是「这个参数我忽略了」。
 * 规格要求「非法参数被忽略并提示」，所以这里只在取值合法时才采用。
 */
function initialDrilldown(): DrilldownFilter {
  const params = currentParams();
  // 用 getAll 而不是 get：多选筛选会把同名参数重复写进地址
  // （`?module=a&module=b`），get 只拿到第一个，刷新后就少了一半筛选条件。
  const modules = params
    .getAll("module")
    .map((value) => value.trim())
    .filter((value) => value.length > 0);
  const periods = params
    .getAll("period")
    .map((value) => value.trim())
    .filter((value) => value.length > 0);
  const rawGranularity = params.get("granularity");
  const granularity: TrendGranularity | undefined =
    rawGranularity === "week" || rawGranularity === "month" ? rawGranularity : undefined;
  // 没有 period 时 granularity 没有意义，一并丢掉
  return {
    modules: modules.length > 0 ? modules : undefined,
    periods: periods.length > 0 ? periods : undefined,
    granularity: periods.length > 0 ? granularity : undefined,
  };
}

/** 从 URL 取初始风险等级（仓库管理页点「高风险提交」时带入）。 */
function initialRiskLevel(): string | null {
  const raw = currentParams().get("riskLevel");
  return raw === "HIGH" || raw === "MEDIUM" || raw === "LOW" ? raw : null;
}

/** 从 URL 取当前页签（repositories / risks / dashboard / debug）。 */
function initialPage(): PageKey {
  if (initialCommitHash()) return "detail";
  if (currentParams().get("view") === "debug") return "debug";
  if (currentParams().get("view") === "dashboard") return "dashboard";
  if (initialRepositoryId() !== null) return "risks";
  return "repositories";
}

/** 把视图写回地址栏，刷新或分享链接时能回到同一视图。 */
function syncUrl(
  page: PageKey,
  repositoryId: number | null,
  commitHash: string | null,
  mode: "push" | "replace" = "replace",
  drilldown?: DrilldownFilter,
): void {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams();
  if (page === "debug") params.set("view", "debug");
  if (page === "dashboard") params.set("view", "dashboard");
  if (repositoryId !== null) params.set("repoId", String(repositoryId));
  if (commitHash) params.set("commit", commitHash);
  // 筛选条件写进地址：刷新、后退、分享链接都能回到同一视图。
  // 多值用 append：用 set 会把同名参数覆盖成最后一个，分享出去的链接
  // 就只带了一个模块，对方看到的条数和你不一样。
  for (const module of drilldown?.modules ?? []) params.append("module", module);
  for (const period of drilldown?.periods ?? []) params.append("period", period);
  if (drilldown?.periods && drilldown.periods.length > 0) {
    params.set("granularity", drilldown.granularity ?? "month");
  }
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
  // 下钻筛选：趋势图点过来、或从地址栏回填。是页面与地址栏的同一份事实来源
  const [drilldown, setDrilldown] = useState<DrilldownFilter>(initialDrilldown);
  // 从仓库管理页「高风险提交」点进来时带入的等级筛选
  const [initialLevel, setInitialLevel] = useState<string | null>(initialRiskLevel);
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [themeMode, setThemeMode] = useState<ThemeMode>(() => {
    if (typeof window === "undefined") return "light";
    return window.localStorage.getItem("jit-theme") === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    apiGet<HealthSummary & { app: string }>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  // 浏览器前进/后退应回到对应视图。此前一律 replaceState，地址栏虽正确，
  // 但浏览器历史里没有独立页面，用户按返回键会直接离开应用。
  useEffect(() => {
    const onPopState = () => {
      setPage(initialPage());
      setRepositoryId(initialRepositoryId());
      setSelectedCommit(initialCommitHash());
      // 后退/前进也要恢复筛选，否则地址栏变了、列表还是旧的
      setDrilldown(initialDrilldown());
      setInitialLevel(initialRiskLevel());
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    const labels: Record<PageKey, string> = {
      repositories: "仓库管理",
      risks: "风险提交",
      detail: "提交详情",
      dashboard: "趋势概览",
      debug: "调试台",
    };
    document.title = `${labels[page]} · 即时软件缺陷预测`;
  }, [page]);

  useEffect(() => {
    document.documentElement.dataset.theme = themeMode;
    document.documentElement.style.colorScheme = themeMode;
    window.localStorage.setItem("jit-theme", themeMode);
  }, [themeMode]);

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
    setPage("risks");
    syncUrl("risks", repositoryId, null, "push");
  };

  const openRiskList = (id: number) => {
    setRepositoryId(id);
    setSelectedCommit(null);
    // 从仓库管理进列表时要清掉上次的下钻条件，否则会「点高风险提交却只看到某个模块」
    setDrilldown({});
    setPage("risks");
    syncUrl("risks", id, null, "push", {});
  };

  /**
   * 趋势图下钻：带上时间桶跳到风险列表。
   *
   * 用 `push` 而不是 `replace`：下钻是一次导航，用户需要能按后退回到趋势图。
   */
  const drillToPeriod = (period: string, granularity: TrendGranularity) => {
    if (repositoryId === null) return;
    // 下钻是「我要专门看这个时间桶」的明确动作，所以只带这一个取值：
    // 若沿用旧的模块筛选，用户会看到比预期少的数据而且不知道原因。
    const next: DrilldownFilter = { periods: [period], granularity };
    setDrilldown(next);
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", repositoryId, null, "push", next);
  };

  /** 趋势图下钻：带上模块跳到风险列表。 */
  const drillToModule = (module: string) => {
    if (repositoryId === null) return;
    const next: DrilldownFilter = { modules: [module] };
    setDrilldown(next);
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", repositoryId, null, "push", next);
  };

  /**
   * 仓库管理页「高风险提交」数字被点击：进该仓库风险列表并筛高风险。
   *
   * 那个红数字是最想被点的地方，但它此前只是个死数字。
   */
  const drillToHighRisk = (id: number) => {
    setRepositoryId(id);
    setSelectedCommit(null);
    setDrilldown({});
    setInitialLevel("HIGH");
    setPage("risks");
    // riskLevel 也写进地址，刷新与分享后才能复现「只看高风险」这个视图
    const params = new URLSearchParams({ repoId: String(id), riskLevel: "HIGH" });
    window.history.pushState(null, "", `${window.location.pathname}?${params.toString()}`);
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

  /**
   * 某个仓库被移除后，清掉指向它的选中状态。
   *
   * 不清的话，`repositoryId` 会留在一个已不存在的仓库上：切到风险提交页
   * 只会看到 404，而用户刚刚才在仓库管理页把它删掉，会觉得系统坏了。
   */
  const forgetRemovedRepository = (removedId: number) => {
    if (repositoryId !== removedId) return;
    setRepositoryId(null);
    setSelectedCommit(null);
    syncUrl(page, null, null, "replace");
  };

  const backToRiskList = () => {
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", repositoryId, null, "push");
  };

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
        <AppLayout
          active={page}
          context={repositoryId !== null ? `仓库 #${repositoryId}` : null}
          health={health}
          onNavigate={navigate}
          themeMode={themeMode}
          onToggleTheme={() =>
            setThemeMode((value) => (value === "dark" ? "light" : "dark"))
          }
        >
          {page === "repositories" && (
            <RepositoryListPage
              onOpenRiskList={openRiskList}
              onOpenHighRisk={drillToHighRisk}
onRepositoryRemoved={forgetRemovedRepository}            />
          )}

          {page === "risks" && (
            <RiskListPage
              // key 让下钻条件变化时重挂载：页面内的 level/sort/page 是本地 state，
              // 不重挂载会出现「换了筛选但页码还停在第 3 页」这种不合法的组合
              // key 让下钻条件变化时重挂载：模块/时间筛选的初始值只在挂载时读一次，
              // 不重挂载会出现「从趋势图换了个模块，列表还停在原来那批数据」。
              key={`${(drilldown.modules ?? []).join(",")}|${(drilldown.periods ?? []).join(",")}|${
                drilldown.granularity ?? ""
              }|${initialLevel ?? ""}`}
              initialRepositoryId={repositoryId}
              initialRiskLevel={initialLevel}
              onRepositoryChange={selectRepository}
              onSelectCommit={openDetail}
              drilldown={drilldown}
              onFiltersChange={(filters) => {
                // 把全部筛选写回地址栏。用 replace 而非 push：
                // 连续改筛选不应该在历史里堆一串条目，后退一次就跳好几步。
                const params = new URLSearchParams();
                if (repositoryId !== null) params.set("repoId", String(repositoryId));
                for (const module of filters.modules ?? []) params.append("module", module);
                for (const period of filters.periods ?? []) params.append("period", period);
                if (filters.periods && filters.periods.length > 0) {
                  params.set("granularity", filters.granularity ?? "month");
                }
                if (filters.riskLevel) params.set("riskLevel", filters.riskLevel);
                if (filters.sort && filters.sort !== "risk_desc") {
                  params.set("sort", filters.sort);
                }
                const search = params.toString();
                window.history.replaceState(
                  null,
                  "",
                  search ? `${window.location.pathname}?${search}` : window.location.pathname,
                );
              }}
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
                onDrillPeriod={drillToPeriod}
                onDrillModule={drillToModule}
                onDrillHighRisk={
                  repositoryId === null ? undefined : () => drillToHighRisk(repositoryId)
                }
              />
            </Suspense>
          )}

          {page === "debug" && <DebugPage initialRepositoryId={repositoryId} />}

          {health && health.database !== "ok" && (
            <p className="form-hint">后端数据库状态：{health.database}</p>
          )}
        </AppLayout>
      </AntApp>
    </ConfigProvider>
  );
}
