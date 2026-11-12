import { Alert, Button, InputNumber, Select, Space, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import { fetchModels, modelLabel } from "../api/models";
import type { ModelRun } from "../api/models";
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
import { DemoEvaluationPage } from "./DemoEvaluationPage";

const METRICS: { key: keyof ModelRun; label: string }[] = [
  { key: "auc", label: "AUC" },
  { key: "f1", label: "F1" },
  { key: "precision", label: "Precision" },
  // 与 Recall@20%LOC 区分：这一列按高风险阈值判定正类（C8）
  { key: "recall", label: "Recall（阈值）" },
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

/** 评估页（九宫格 ⑥）：设置风险阈值，并按仓库查看模型评估指标。 */
export function EvaluationPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoEvaluationPage />;
  return <EvaluationPageInner />;
}

function EvaluationPageInner() {
  const { repo } = useConsoleState();
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [models, setModels] = useState<ModelRun[]>([]);
  const [high, setHigh] = useState(0.7);
  const [medium, setMedium] = useState(0.3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    fetchRepositories(1, 100)
      .then((page) => setRepositories(page.items))
      .catch((cause) => setError(asApiError(cause).message));
  }, []);

  /** 拉取本仓库模型；F1 / Precision / Recall 由后端按当前阈值实时重算（C8）。 */
  const loadModels = (repositoryId: number) =>
    fetchModels()
      .then((data) =>
        setModels(data.items.filter((item) => item.repository_id === repositoryId)),
      )
      .catch((cause) => setError(asApiError(cause).message));

  useEffect(() => {
    if (repo === null) {
      setModels([]);
      return;
    }
    fetchRepository(repo)
      .then((repository) => {
        setHigh(repository.threshold_high ?? 0.7);
        setMedium(repository.threshold_medium ?? 0.3);
      })
      .catch((cause) => setError(asApiError(cause).message));
    void loadModels(repo);
  }, [repo]);

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      { title: "模型", dataIndex: "name", width: 220 },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 140,
        render: (type: string) => modelLabel(type),
      },
      ...METRICS.map((metricItem) => ({
        title: metricItem.label,
        key: metricItem.key as string,
        width: 110,
        render: (_: unknown, row: ModelRun) =>
          metric(row[metricItem.key] as number | null),
      })),
    ],
    [],
  );

  const handleSave = async () => {
    if (repo === null) return;
    if (medium >= high) {
      setError("中风险阈值必须小于高风险阈值");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await updateThreshold(repo, { high, medium });
      // 指标是后端按新阈值实时重算的，这里必须重新拉一次才能看到变化
      await loadModels(repo);
      setNote(`已保存阈值，重算 ${result.regraded} 条既有预测的等级，模型指标已按新阈值更新`);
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
      description="按仓库设置风险阈值并查看模型指标；改阈值后既有预测等级会立即重算。"
    >
      <SectionCard title="风险阈值" description="⑥ 预测性能评估">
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
          <span className="muted">高风险阈值</span>
          <InputNumber
            min={0.01}
            max={0.99}
            step={0.05}
            value={high}
            onChange={(v) => setHigh(Number(v ?? 0.7))}
          />
          <span className="muted">中风险阈值</span>
          <InputNumber
            min={0.01}
            max={0.99}
            step={0.05}
            value={medium}
            onChange={(v) => setMedium(Number(v ?? 0.3))}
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
          <Alert
            type="error"
            showIcon
            message={error}
            style={{ marginBottom: 12 }}
          />
        )}
        {note && (
          <Alert
            type="success"
            showIcon
            message={note}
            style={{ marginBottom: 12 }}
          />
        )}
        <p className="muted">
          F1 / Precision / Recall 按高风险阈值实时重算，改阈值后自动刷新；
          本变更之前训练的模型没有留存测试集打分，显示训练时的 0.5 口径值。
          AUC 与 Recall@20%LOC 与阈值无关。
        </p>
      </SectionCard>

      <SectionCard title="本仓库模型指标" description="按 AUC 降序">
        {repo === null ? (
          <DataState
            kind="empty"
            title="先选择仓库"
            message="选择仓库后展示该仓库已训练模型的评估指标。"
          />
        ) : (
          <Table<ModelRun>
            rowKey="id"
            size="small"
            dataSource={models}
            columns={columns}
            pagination={false}
            scroll={{ x: 1000 }}
          />
        )}
      </SectionCard>
    </PageFrame>
  );
}
