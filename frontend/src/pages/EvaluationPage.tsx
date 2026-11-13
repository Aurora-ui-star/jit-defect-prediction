import { Alert, Button, Checkbox, InputNumber, Select, Space, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  ALL_METRIC_KEYS,
  describeModelScope,
  fetchModels,
  modelLabel,
} from "../api/models";
import type { MetricKey, ModelRun } from "../api/models";
import {
  fetchRepositories,
  fetchRepository,
  updateThreshold,
} from "../api/repositories";
import type { Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { setConsoleState, useConsoleState } from "../state/consoleState";
import { DEFECT_THRESHOLD } from "../utils/risk";
import { DemoEvaluationPage } from "./DemoEvaluationPage";

/** 指标列定义；`key` 必须与后端 `METRIC_KEYS` 一致，否则 `?metrics=` 会被拒。 */
const METRICS: { key: MetricKey; label: string }[] = [
  { key: "auc", label: "AUC" },
  { key: "f1", label: "F1" },
  { key: "precision", label: "Precision" },
  { key: "recall", label: "Recall" },
  { key: "mcc", label: "MCC" },
  { key: "recall_at_20pct_loc", label: "Recall@20%LOC" },
  { key: "popt", label: "Popt" },
];

function repoLabel(repo: Repository): string {
  return repo.url.replace(/^https?:\/\/github\.com\//, "");
}

function metric(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toFixed(3);
}

/** 模型来源：无归属仓库是全局模型，其余都是本仓库训练出来的。 */
function scopeOf(model: ModelRun): "repo" | "global" {
  return model.repository_id === null || model.repository_id === undefined
    ? "global"
    : "repo";
}

/** 评估页（九宫格 ⑥）：设置缺陷阈值，按勾选的指标查看模型评估结果。 */
export function EvaluationPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoEvaluationPage />;
  return <EvaluationPageInner />;
}

function EvaluationPageInner() {
  const { repo } = useConsoleState();
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [models, setModels] = useState<ModelRun[]>([]);
  const [visibleMetrics, setVisibleMetrics] = useState<MetricKey[]>([...ALL_METRIC_KEYS]);
  const [threshold, setThreshold] = useState<number>(DEFECT_THRESHOLD);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    fetchRepositories(1, 100)
      .then((page) => setRepositories(page.items))
      .catch((cause) => setError(asApiError(cause).message));
  }, []);

  useEffect(() => {
    if (repo === null) {
      setModels([]);
      return;
    }
    fetchRepository(repo)
      .then((repository) => {
        setThreshold(repository.threshold ?? DEFECT_THRESHOLD);
      })
      .catch((cause) => setError(asApiError(cause).message));
  }, [repo]);

  // 勾选的指标变化时只拉需要的列；模型清单同时包含本仓库模型与全局兜底模型
  useEffect(() => {
    if (repo === null) return;
    let cancelled = false;
    fetchModels(visibleMetrics)
      .then((data) => {
        if (cancelled) return;
        setModels(
          data.items.filter(
            (item) => item.repository_id === repo || item.repository_id == null,
          ),
        );
      })
      .catch((cause) => setError(asApiError(cause).message));
    return () => {
      cancelled = true;
    };
  }, [repo, visibleMetrics]);

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      { title: "模型", dataIndex: "name", width: 220 },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 140,
        render: (type: string) => modelLabel(type),
      },
      {
        title: "来源",
        key: "scope",
        width: 130,
        render: (_: unknown, row: ModelRun) => (
          <Tag color={scopeOf(row) === "global" ? "blue" : undefined}>
            {describeModelScope(scopeOf(row), row.repository_id)}
          </Tag>
        ),
      },
      ...METRICS.filter((item) => visibleMetrics.includes(item.key)).map((item) => ({
        title: item.label,
        key: item.key,
        width: 110,
        render: (_: unknown, row: ModelRun) => metric(row[item.key] as number | null),
      })),
      {
        title: "评估阈值",
        key: "threshold",
        width: 100,
        render: (_: unknown, row: ModelRun) =>
          row.threshold === null || row.threshold === undefined
            ? "—"
            : row.threshold.toFixed(2),
      },
    ],
    [visibleMetrics],
  );

  const handleSave = async () => {
    if (repo === null) return;
    if (!(threshold > 0 && threshold < 1)) {
      setError("阈值需满足 0 < 阈值 < 1");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await updateThreshold(repo, { threshold });
      const detail =
        result.metrics_recomputed > 0
          ? `，${result.metrics_recomputed} 个模型的指标已按新阈值重算`
          : "";
      setNote(
        `已保存阈值 ${threshold.toFixed(2)}，重算 ${result.regraded} 条既有预测的结论${detail}`,
      );
      // 指标已落库变更，重新拉一次当前勾选的列
      const data = await fetchModels(visibleMetrics);
      setModels(
        data.items.filter(
          (item) => item.repository_id === repo || item.repository_id == null,
        ),
      );
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageFrame
      eyebrow="模型与评估"
      title="模型评估"
      description="按仓库设置缺陷阈值并查看模型指标；改阈值后既有预测结论与分类指标会立即重算。"
    >
      <SectionCard title="缺陷阈值" description="⑥ 预测性能评估">
        <Space wrap size="middle" style={{ marginBottom: 12 }}>
          <span className="muted">仓库</span>
          <Select
            style={{ minWidth: 240 }}
            placeholder="选择仓库"
            value={repo ?? undefined}
            onChange={(value) => setConsoleState({ repo: value })}
            options={repositories.map((item) => ({
              value: item.id,
              label: repoLabel(item),
            }))}
          />
          <span className="muted">缺陷阈值</span>
          <InputNumber
            aria-label="缺陷阈值"
            min={0.01}
            max={0.99}
            step={0.01}
            precision={2}
            value={threshold}
            onChange={(v) => setThreshold(Number(v ?? DEFECT_THRESHOLD))}
          />
          <Button
            type="primary"
            loading={busy}
            disabled={repo === null}
            onClick={() => void handleSave()}
          >
            保存阈值
          </Button>
        </Space>
        {error && (
          <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />
        )}
        {note && (
          <Alert type="success" showIcon message={note} style={{ marginBottom: 12 }} />
        )}
        <p className="muted">
          缺陷概率 ≥ 阈值判为「有缺陷」，否则「无缺陷」；未单独设置的仓库沿用全局 0.50。
          F1 / Precision / Recall / MCC 按上面这组模型的评估阈值计算，改阈值后重算；
          AUC 只依赖概率排序，不随阈值变化。
        </p>
      </SectionCard>

      <SectionCard title="模型指标" description="本仓库模型与全局模型，按 AUC 降序">
        {repo === null ? (
          <DataState
            kind="empty"
            title="先选择仓库"
            message="选择仓库后展示该仓库已训练模型的评估指标。"
          />
        ) : (
          <>
            <div className="metric-picker" aria-label="选择展示的指标">
              <span className="filter-label">展示指标</span>
              <Checkbox.Group
                value={visibleMetrics}
                onChange={(values) => setVisibleMetrics(values as MetricKey[])}
                options={METRICS.map((item) => ({
                  value: item.key,
                  label: item.label,
                }))}
              />
            </div>
            <Table<ModelRun>
              rowKey="id"
              size="small"
              dataSource={models}
              columns={columns}
              pagination={false}
              scroll={{ x: 1100 }}
              locale={{ emptyText: "该仓库还没有训练过模型" }}
            />
          </>
        )}
      </SectionCard>
    </PageFrame>
  );
}
