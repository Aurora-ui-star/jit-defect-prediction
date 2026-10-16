import { useEffect, useState } from "react";

import { apiGet } from "./api/client";
import { CommitDetailPage } from "./pages/CommitDetailPage";
import { RiskListPage } from "./pages/RiskListPage";

interface HealthData {
  status: string;
  app: string;
  version: string;
  database: string;
}

const DEFAULT_REPOSITORY_ID = 1;

function currentParams(): URLSearchParams {
  return new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
}

/** 从 URL 的 repoId 参数取初始仓库 ID；缺失或非法时用默认值。 */
function initialRepositoryId(): number {
  const parsed = Number(currentParams().get("repoId"));
  return Number.isInteger(parsed) && parsed > 0 ? parsed : DEFAULT_REPOSITORY_ID;
}

/** 从 URL 的 commit 参数取初始提交哈希，便于直接分享详情链接。 */
function initialCommitHash(): string | null {
  const raw = currentParams().get("commit");
  return raw && raw.trim() ? raw.trim() : null;
}

/** 把当前视图写回地址栏，刷新或分享链接时能回到同一视图。 */
function syncUrl(repositoryId: number, commitHash: string | null): void {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams();
  params.set("repoId", String(repositoryId));
  if (commitHash) params.set("commit", commitHash);
  window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
}

export default function App() {
  const [repositoryId, setRepositoryId] = useState(initialRepositoryId);
  const [repositoryIdText, setRepositoryIdText] = useState(() => String(initialRepositoryId()));
  const [selectedCommit, setSelectedCommit] = useState<string | null>(initialCommitHash);
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    apiGet<HealthData>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const applyRepositoryId = () => {
    const parsed = Number(repositoryIdText);
    if (!Number.isInteger(parsed) || parsed <= 0) return;
    setRepositoryId(parsed);
    // 详情属于具体仓库下的提交，换仓库时回到列表
    setSelectedCommit(null);
    syncUrl(parsed, null);
  };

  const openDetail = (commitHash: string) => {
    setSelectedCommit(commitHash);
    syncUrl(repositoryId, commitHash);
  };

  const backToList = () => {
    setSelectedCommit(null);
    syncUrl(repositoryId, null);
  };

  return (
    <main className="page">
      <header className="header">
        <h1>即时软件缺陷预测系统</h1>
        <p className="subtitle">
          JIT Defect Prediction System · {selectedCommit ? "提交详情" : "风险提交列表"}
          {health && (
            <span className="muted">
              {" "}
              · 后端 {health.status} / 数据库 {health.database}
            </span>
          )}
        </p>
      </header>

      {!selectedCommit && (
        <>
          <div className="toolbar">
            <label className="filter-item" htmlFor="repository-id">
              <span>仓库 ID</span>
              <input
                id="repository-id"
                value={repositoryIdText}
                inputMode="numeric"
                size={6}
                onChange={(event) => setRepositoryIdText(event.target.value)}
              />
            </label>
            <button type="button" onClick={applyRepositoryId}>
              查询
            </button>
            <span className="muted">仓库管理页（任务 8.1）完成后，将改为从仓库列表进入</span>
          </div>

          {/* 用 key 强制重建，切换仓库时自动重置筛选与页码 */}
          <RiskListPage
            key={repositoryId}
            repositoryId={repositoryId}
            onSelectCommit={openDetail}
          />
        </>
      )}

      {selectedCommit && (
        <CommitDetailPage commitHash={selectedCommit} onBack={backToList} />
      )}
    </main>
  );
}
