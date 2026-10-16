import { useEffect, useState } from "react";

import { apiGet } from "./api/client";
import { CommitDetailPage } from "./pages/CommitDetailPage";
import { RepositoryListPage } from "./pages/RepositoryListPage";
import { RiskListPage } from "./pages/RiskListPage";

interface HealthData {
  status: string;
  app: string;
  version: string;
  database: string;
}

function currentParams(): URLSearchParams {
  return new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
}

/** 从 URL 的 repoId 参数取仓库 ID；缺失或非法时返回 null，表示停在仓库管理页。 */
function initialRepositoryId(): number | null {
  const parsed = Number(currentParams().get("repoId"));
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

/** 从 URL 的 commit 参数取初始提交哈希，便于直接分享详情链接。 */
function initialCommitHash(): string | null {
  const raw = currentParams().get("commit");
  return raw && raw.trim() ? raw.trim() : null;
}

/**
 * 把当前视图写回地址栏，刷新或分享链接时能回到同一视图。
 * 无仓库时清空查询串，回到仓库管理页。
 */
function syncUrl(repositoryId: number | null, commitHash: string | null): void {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams();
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
  const [repositoryId, setRepositoryId] = useState<number | null>(initialRepositoryId);
  const [selectedCommit, setSelectedCommit] = useState<string | null>(initialCommitHash);
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    apiGet<HealthData>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const openRiskList = (id: number) => {
    setRepositoryId(id);
    setSelectedCommit(null);
    syncUrl(id, null);
  };

  const openDetail = (commitHash: string) => {
    setSelectedCommit(commitHash);
    syncUrl(repositoryId, commitHash);
  };

  const backToRiskList = () => {
    setSelectedCommit(null);
    syncUrl(repositoryId, null);
  };

  const backToRepositories = () => {
    setRepositoryId(null);
    setSelectedCommit(null);
    syncUrl(null, null);
  };

  const view =
    selectedCommit !== null ? "提交详情" : repositoryId !== null ? "风险提交列表" : "仓库管理";

  return (
    <main className="page">
      <header className="header">
        <h1>即时软件缺陷预测系统</h1>
        <p className="subtitle">
          JIT Defect Prediction System · {view}
          {health && (
            <span className="muted">
              {" "}
              · 后端 {health.status} / 数据库 {health.database}
            </span>
          )}
        </p>
      </header>

      {repositoryId === null && <RepositoryListPage onOpenRiskList={openRiskList} />}

      {repositoryId !== null && selectedCommit === null && (
        <>
          <div className="toolbar">
            <button type="button" onClick={backToRepositories}>
              ← 返回仓库列表
            </button>
            <span className="muted">仓库 #{repositoryId}</span>
          </div>
          {/* 用 key 强制重建，切换仓库时自动重置筛选与页码 */}
          <RiskListPage
            key={repositoryId}
            repositoryId={repositoryId}
            onSelectCommit={openDetail}
          />
        </>
      )}

      {repositoryId !== null && selectedCommit !== null && (
        <CommitDetailPage commitHash={selectedCommit} onBack={backToRiskList} />
      )}
    </main>
  );
}
