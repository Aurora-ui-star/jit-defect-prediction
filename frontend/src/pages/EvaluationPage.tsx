import {
  Alert,
  Button,
  InputNumber,
  Slider,
  Space,
  Table,
  Tag,
} from "antd";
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
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { ModelFilterToolbar } from "../components/model/ModelFilterToolbar";
import type { ModelSourceKind } from "../components/model/ModelFilterToolbar";
import {
  FeatureSetGainCard,
  MultiModelCompareCard,
} from "../components/model/ModelInsightCards";
import { setConsoleState, useConsoleState } from "../state/consoleState";
import {
  CLASSIC_MODEL_TYPES,
  compareModelsByDefault,
  featureSetOrder,
  modelOrderIndex,
} from "../utils/modelOrder";
import {
  MODEL_METRIC_COLUMNS,
  featureSetLabel,
  metricText,
  modelDisplayName,
} from "../utils/modelTable";
import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
} from "../utils/repositoryLabel";
import type { ModelScope } from "../api/types";
import { DEFECT_THRESHOLD } from "../utils/risk";
import { DemoEvaluationPage } from "./DemoEvaluationPage";
import { useAutoRefresh } from "../hooks/useAutoRefresh";

const SOURCE_TAG_COLORS: Record<ModelScope, string | undefined> = {
  repo: undefined,
  global: "blue",
  dataset: "geekblue",
  cross: "orange",
};

/** 模型来源：优先用后端给的 scope，缺省时按是否有归属仓库推断。 */
function scopeOf(model: ModelRun): ModelScope {
  if (model.scope) return model.scope;
  return model.repository_id == null ? "global" : "repo";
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
  const [showHistory, setShowHistory] = useState(false);
  const [algorithmCategory, setAlgorithmCategory] = useState<
    "all" | "classic" | "deep"
  >("all");
  const [featureSetFilter, setFeatureSetFilter] = useState<
    "all" | "kamei14" | "kamei14+semantic"
  >("all");
  const [threshold, setThreshold] = useState<number>(DEFECT_THRESHOLD);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  /** 模型来源：仓库模型 / 全局模型 / 数据集模型，配合右侧下拉选择具体仓库或数据集。 */
  const [sourceKind, setSourceKind] = useState<ModelSourceKind>("repo");
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetKey, setDatasetKey] = useState<string | null>(null);

  useEffect(() => {
    fetchRepositories(1, 100)
      .then((page) => setRepositories(page.items))
      .catch((cause) => setError(asApiError(cause).message));
  }, []);

  useEffect(() => {
    fetchDatasets()
      .then((data) => {
        setDatasets(data.items);
        setDatasetKey((current) => current ?? data.items[0]?.dataset_key ?? null);
      })
      .catch(() => setDatasets([]));
  }, []);

  /** 一次拉全量模型，来源、算法与特征集的筛选都在前端做，勾选指标只裁剪列。 */
  const loadModels = () =>
    fetchModels()
      .then((data) => setModels(data.items))
      .catch((cause) => setError(asApiError(cause).message));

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

  // 只按仓库重拉：指标列由前端按勾选裁剪，不需要为勾选变化再请求一次
  useEffect(() => {
    if (repo === null) return;
    void loadModels();
  }, [repo]);

  // 训练/阈值变更后会自动重算指标；其它页面广播或回到本页时重拉一次
  useAutoRefresh(() => {
    if (repo !== null) void loadModels();
  });

  /** 先按「来源」筛出模型：仓库模型只看本仓库，全局/数据集模型各看自己的。 */
  const sourceModels = useMemo(
    () =>
      models.filter((model) => {
        const scope =
          model.scope ?? (model.repository_id == null ? "global" : "repo");
        if (sourceKind === "global") return scope === "global";
        if (sourceKind === "dataset") {
          return (
            scope === "dataset" &&
            (datasetKey === null || model.dataset_key === datasetKey)
          );
        }
        return scope !== "dataset" && model.repository_id === repo;
      }),
    [models, sourceKind, datasetKey, repo],
  );

  /**
   * 每次训练都会追加 8 条模型记录，对比训练再追加 16 条；评估页过去把所有历史
   * 平铺出来，导致同一算法重复出现多次。默认按「算法 × 特征集」只保留最新一条，
   * 完整历史仍可由开关展开。
   */
  const filteredModels = useMemo(
    () =>
      sourceModels.filter((model) => {
        const categoryMatches =
          algorithmCategory === "all" ||
          (algorithmCategory === "classic"
            ? CLASSIC_MODEL_TYPES.has(model.model_type)
            : !CLASSIC_MODEL_TYPES.has(model.model_type));
        const featureSetMatches =
          featureSetFilter === "all" || model.feature_set === featureSetFilter;
        return categoryMatches && featureSetMatches;
      }),
    [sourceModels, algorithmCategory, featureSetFilter],
  );

  const latestModels = useMemo(() => {
    const latest = new Map<string, ModelRun>();
    for (const model of filteredModels) {
      const key = `${model.repository_id ?? model.dataset_key ?? "global"}:${model.model_type}:${model.feature_set}`;
      const previous = latest.get(key);
      const currentTime = model.trained_at ?? "";
      const previousTime = previous?.trained_at ?? "";
      if (
        previous === undefined ||
        currentTime > previousTime ||
        (currentTime === previousTime && model.id > previous.id)
      ) {
        latest.set(key, model);
      }
    }
    return [...latest.values()].sort(compareModelsByDefault);
  }, [filteredModels]);

  const displayModels = useMemo(
    () =>
      showHistory
        ? [...filteredModels].sort(compareModelsByDefault)
        : latestModels,
    [filteredModels, latestModels, showHistory],
  );
  const hiddenHistoryCount = filteredModels.length - latestModels.length;
  const repositoryOptions = useMemo(
    () =>
      repositories.map((item) => ({
        value: String(item.id),
        label: formatRepositoryLabel(item),
      })),
    [repositories],
  );
  const datasetOptions = useMemo(
    () =>
      datasets.map((item) => ({
        value: item.dataset_key,
        label: `${item.name}（${item.sample_count} 条）`,
      })),
    [datasets],
  );

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        width: 220,
        sorter: compareModelsByDefault,
        render: (_: unknown, row: ModelRun) => (
          <strong>{modelDisplayName(row)}</strong>
        ),
      },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 140,
        sorter: (left: ModelRun, right: ModelRun) =>
          modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type),
        render: (type: string) => modelLabel(type),
      },
      {
        title: "特征集",
        dataIndex: "feature_set",
        width: 150,
        sorter: (left: ModelRun, right: ModelRun) =>
          featureSetOrder(left.feature_set) - featureSetOrder(right.feature_set),
        render: (value: string) => (
          <Tag color={value === "kamei14" ? "default" : "blue"}>
            {featureSetLabel(value)}
          </Tag>
        ),
      },
      {
        title: "来源",
        key: "scope",
        width: 130,
        sorter: (left: ModelRun, right: ModelRun) =>
          scopeOf(left).localeCompare(scopeOf(right)),
        render: (_: unknown, row: ModelRun) => (
          <Tag color={SOURCE_TAG_COLORS[scopeOf(row)]}>
            {describeModelScope(
              scopeOf(row),
              row.repository_id == null
                ? null
                : formatRepositoryLabelById(row.repository_id, repositories),
            )}
          </Tag>
        ),
      },
      ...MODEL_METRIC_COLUMNS.filter((item) =>
        visibleMetrics.includes(item.key),
      ).map((item) => ({
        title: item.label,
        key: item.key,
        width: 110,
        sorter: (left: ModelRun, right: ModelRun) => {
          const leftValue = left[item.key] as number | null;
          const rightValue = right[item.key] as number | null;
          if (leftValue === null && rightValue === null) return 0;
          if (leftValue === null) return 1;
          if (rightValue === null) return -1;
          return leftValue - rightValue;
        },
        render: (_: unknown, row: ModelRun) =>
          metricText(row[item.key] as number | null),
      })),
      {
        // 与 Recall@20%LOC 区分：这一列按缺陷阈值判定正类（C8），随阈值变化
        title: "Recall（阈值）",
        key: "recall",
        width: 120,
        render: (_: unknown, row: ModelRun) => metricText(row.recall),
      },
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
    [repositories, visibleMetrics],
  );

  const handleSave = async () => {
    if (!(threshold > 0 && threshold < 1)) {
      setError("阈值需满足 0 < 阈值 < 1");
      return;
    }
    const target = repo ?? repositories[0]?.id ?? null;
    if (target === null) {
      setError("还没有接入任何仓库，无法保存阈值");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await updateThreshold(target, { threshold });
      setNote(
        `已保存阈值 ${threshold.toFixed(2)}，${result.repositories} 个仓库、${result.regraded} 条预测已重算`,
      );
      // 指标是后端按新阈值实时重算的，这里必须重新拉一次才能看到变化
      await loadModels();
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
      description="设置缺陷阈值并查看模型指标；改阈值后全部仓库的预测结论与分类指标都会立即重算。"
    >
      <SectionCard title="缺陷阈值" description="⑥ 预测性能评估">
        <Space wrap size="middle" style={{ marginBottom: 12 }}>
          <span className="muted">缺陷阈值</span>
          <Slider
            ariaLabelForHandle="缺陷阈值滑块"
            min={0.1}
            max={0.9}
            step={0.01}
            value={threshold}
            onChange={setThreshold}
            style={{ width: 180 }}
          />
          <InputNumber
            aria-label="缺陷阈值"
            min={0.01}
            max={0.99}
            step={0.01}
            precision={2}
            value={threshold}
            onChange={(v) => setThreshold(Number(v ?? DEFECT_THRESHOLD))}
          />
          <Button type="primary" loading={busy} onClick={() => void handleSave()}>
            保存阈值
          </Button>
        </Space>
        {error && (
          <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />
        )}
        {note && (
          <Alert type="success" showIcon message={note} style={{ marginBottom: 12 }} />
        )}
      </SectionCard>

      <SectionCard
        title="模型指标"
      >
        {sourceKind === "repo" && repo === null ? (
          <DataState
            kind="empty"
            title="先选择仓库"
            message="选择仓库后展示该仓库已训练模型的评估指标。"
          />
        ) : (
          <>
            <ModelFilterToolbar
              sourceKind={sourceKind}
              onSourceKindChange={(kind) => {
                setSourceKind(kind);
                setSelected([]);
              }}
              sourceOptions={
                sourceKind === "dataset" ? datasetOptions : repositoryOptions
              }
              sourceValue={
                sourceKind === "global"
                  ? undefined
                  : sourceKind === "dataset"
                    ? (datasetKey ?? undefined)
                    : repo === null
                      ? undefined
                      : String(repo)
              }
              onSourceChange={(value) => {
                if (sourceKind === "dataset") {
                  setDatasetKey(value);
                } else {
                  setConsoleState({ repo: Number(value) });
                }
                setSelected([]);
              }}
              sourceDisabled={sourceKind === "global"}
              sourcePlaceholder={
                sourceKind === "global" ? "全局模型无需选择" : "请选择"
              }
              algorithmCategory={algorithmCategory}
              onAlgorithmCategoryChange={setAlgorithmCategory}
              featureSetFilter={featureSetFilter}
              onFeatureSetFilterChange={setFeatureSetFilter}
              visibleMetrics={visibleMetrics}
              onVisibleMetricsChange={setVisibleMetrics}
              showHistory={showHistory}
              onShowHistoryChange={setShowHistory}
              hiddenHistoryCount={hiddenHistoryCount}
              onReset={() => {
                setAlgorithmCategory("all");
                setFeatureSetFilter("all");
                setVisibleMetrics([...ALL_METRIC_KEYS]);
                setShowHistory(false);
              }}
            />
            <Alert
              type="info"
              showIcon
              message="同一个算法出现两行是正常的：一行只用 Kamei 14 维专家特征，另一行加入 CodeBERT 语义特征；对照两行指标即可判断语义特征是否带来增益。"
              style={{ marginBottom: 12 }}
            />
            <details className="metric-help">
              <summary>指标说明</summary>
              <ul>
                <li>AUC：整体区分有缺陷 / 无缺陷提交的能力，越接近 1 越好。</li>
                <li>F1：Precision 与 Recall 的调和平均，适合类别不平衡场景。</li>
                <li>Precision：被判为高风险的提交中，真正有缺陷的比例。</li>
                <li>MCC：综合四类分类结果的相关系数，比 F1 更稳健。</li>
                <li>Recall@20%LOC：只审查前 20% 代码行时能找出的缺陷比例。</li>
                <li>Popt：effort-aware 指标，越接近 1 越接近理想审查顺序。</li>
              </ul>
            </details>
            <Table<ModelRun>
              rowKey="id"
              size="small"
              dataSource={displayModels}
              columns={columns}
              pagination={false}
              scroll={{ x: 1180 }}
              locale={{ emptyText: "当前来源下还没有训练过模型" }}
              rowSelection={{
                selectedRowKeys: selected,
                onChange: (keys) => setSelected(keys as number[]),
              }}
            />
          </>
        )}
      </SectionCard>

      {sourceModels.length > 0 && (
        <>
          <FeatureSetGainCard models={sourceModels} />
          <MultiModelCompareCard models={sourceModels} selected={selected} />
        </>
      )}
    </PageFrame>
  );
}
