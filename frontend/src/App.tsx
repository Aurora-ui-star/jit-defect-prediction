import { useEffect, useState } from "react";

import { apiGet } from "./api/client";
import { RISK_LABELS, riskLevelOf } from "./utils/risk";

interface HealthData {
  status: string;
  app: string;
  version: string;
  database: string;
}

const SAMPLE_PROBABILITIES = [0.92, 0.7, 0.45, 0.3, 0.09];

export default function App() {
  const [health, setHealth] = useState<HealthData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<HealthData>("/health")
      .then(setHealth)
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <main className="page">
      <header className="header">
        <h1>即时软件缺陷预测系统</h1>
        <p className="subtitle">JIT Defect Prediction System · Sprint 1 环境校验页</p>
      </header>

      <section className="card">
        <h2>后端连通性</h2>
        {error && <p className="error">连接失败：{error}</p>}
        {!error && !health && <p className="muted">检测中…</p>}
        {health && (
          <ul className="facts">
            <li>
              服务状态：<strong>{health.status}</strong>
            </li>
            <li>
              应用：{health.app} v{health.version}
            </li>
            <li>
              数据库：<strong>{health.database}</strong>
            </li>
          </ul>
        )}
      </section>

      <section className="card">
        <h2>风险等级映射（示例）</h2>
        <table className="table">
          <thead>
            <tr>
              <th>缺陷概率</th>
              <th>风险等级</th>
            </tr>
          </thead>
          <tbody>
            {SAMPLE_PROBABILITIES.map((probability) => {
              const level = riskLevelOf(probability);
              return (
                <tr key={probability}>
                  <td>{probability.toFixed(2)}</td>
                  <td>
                    <span className={`tag tag-${level.toLowerCase()}`}>{RISK_LABELS[level]}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </main>
  );
}
