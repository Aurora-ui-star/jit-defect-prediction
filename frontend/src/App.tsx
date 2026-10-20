import { App as AntApp, ConfigProvider, Skeleton } from "antd";
import zhCN from "antd/locale/zh_CN";
import { Suspense, lazy, useEffect, useState } from "react";

import { apiGet } from "./api/client";
import { AppLayout } from "./components/AppLayout";
import type { PageKey } from "./components/AppLayout";
import { CommitDetailPage } from "./pages/CommitDetailPage";
import { RepositoryListPage } from "./pages/RepositoryListPage";
import { RiskListPage } from "./pages/RiskListPage";
import { BRAND } from "./theme/tokens";

// 看板依赖 ECharts（约 940 kB），而多数访问先落在仓库管理页。
// 拆成独立 chunk 按需加载，避免首屏为一张图表付出整包体积。
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })),
);

interface HealthData {
  status: string;
  app: string;
  version: string;
  database: string;
}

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

/** 从 URL 取当前页签（repositories / risks / dashboard）。 */
function initialPage(): PageKey {
  if (initialCommitHash()) return "detail";
  if (currentParams().get("view") === "dashboard") return "dashboard";
  if (initialRepositoryId() !== null) return "risks";
  return "repositories";
}

/** 把视图写回地址栏，刷新或分享链接时能回到同一视图。 */
function syncUrl(page: PageKey, repositoryId: number | null, commitHash: string | null): void {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams();
  if (page === "dashboard") params.set("view", "dashboard");
  if (repositoryId !== null) params.set("repoId", String(repositoryId));
  if (repositoryId !== null && commitHash) params.set("commit", commitHash);
  const search = params.toString();
  window.history.replaceState(
    null,
    "",
    search ? `${window.location.pathname}?${search}` : window.location.pathname,
  );
}

export default function App() {
  const [page, setPage] = useState<PageKey>(initialPage);
  const [repositoryId, setRepositoryId] = useState<number | null>(initialRepositoryId);
  const [selectedCommit, setSelectedCommit] = useState<string | null>(initialCommitHash);
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    apiGet<HealthData>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const navigate = (key: PageKey) => {
    if (key === "repositories") {
      setRepositoryId(null);
      setSelectedCommit(null);
      setPage("repositories");
      syncUrl("repositories", null, null);
      return;
    }
    if (key === "dashboard") {
      setSelectedCommit(null);
      setPage("dashboard");
      syncUrl("dashboard", repositoryId, null);
      return;
    }
    // 风险提交：尚未选择仓库时退回仓库管理页，避免空白页
    if (repositoryId === null) {
      setPage("repositories");
      syncUrl("repositories", null, null);
      return;
    }
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", repositoryId, null);
  };

  const openRiskList = (id: number) => {
    setRepositoryId(id);
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", id, null);
  };

  /** 仅切换看板正在看的仓库，不离开当前页 */
  const selectRepository = (id: number) => {
    setRepositoryId(id);
    syncUrl(page, id, null);
  };

  const openDetail = (hash: string) => {
    setSelectedCommit(hash);
    setPage("detail");
    syncUrl("detail", repositoryId, hash);
  };

  const backToRiskList = () => {
    setSelectedCommit(null);
    setPage("risks");
    syncUrl("risks", repositoryId, null);
  };

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: BRAND,
          borderRadius: 6,
          fontSize: 14,
          colorText: "#1f2329",
          colorTextSecondary: "#8c8c8c",
        },
        components: {
          Table: { headerBg: "#fafafa", headerColor: "#8c8c8c" },
          Card: { borderRadiusLG: 8 },
        },
      }}
    >
      <AntApp>
        <AppLayout
          active={page}
          context={repositoryId !== null ? `仓库 #${repositoryId}` : null}
          onNavigate={navigate}
        >
          {page === "repositories" && <RepositoryListPage onOpenRiskList={openRiskList} />}

          {page === "risks" && repositoryId !== null && (
            <RiskListPage
              key={repositoryId}
              repositoryId={repositoryId}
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

          {health && health.database !== "ok" && (
            <p className="form-hint">后端数据库状态：{health.database}</p>
          )}
        </AppLayout>
      </AntApp>
    </ConfigProvider>
  );
}
