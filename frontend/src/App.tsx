import { useEffect, useState } from "react";

import { apiGet } from "./api/client";
import { RiskListPage } from "./pages/RiskListPage";

interface HealthData {
  status: string;
  app: string;
  version: string;
  database: string;
}

const DEFAULT_REPOSITORY_ID = 1;

/** 从 URL 的 repoId 参数取初始仓库 ID；缺失或非法时用默认值。 */
function initialRepositoryId(): number {
  const raw = new URLSearchParams(window.location.search).get("repoId");
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : DEFAULT_REPOSITORY_ID;
}

export default function App() {
  const [repositoryId, setRepositoryId] = useState(initialRepositoryId);
  const [repositoryIdText, setRepositoryIdText] = useState(() => String(initialRepositoryId()));
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    apiGet<HealthData>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const applyRepositoryId = () => {
    const parsed = Number(repositoryIdText);
    if (Number.isInteger(parsed) && parsed > 0) setRepositoryId(parsed);
  };

  return (
    <main className="page">
      <header className="header">
        <h1>即时软件缺陷预测系统</h1>
        <p className="subtitle">
          JIT Defect Prediction System · 风险提交列表
          {health && (
            <span className="muted">
              {" "}
              · 后端 {health.status} / 数据库 {health.database}
            </span>
          )}
        </p>
      </header>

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
      <RiskListPage key={repositoryId} repositoryId={repositoryId} />
    </main>
  );
}
