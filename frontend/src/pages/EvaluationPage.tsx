import {
  Alert,
  Button,
  Checkbox,
  InputNumber,
  Segmented,
  Select,
  Slider,
  Space,
  Switch,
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
import { setConsoleState, useConsoleState } from "../state/consoleState";
import { DEFECT_THRESHOLD } from "../utils/risk";
import { DemoEvaluationPage } from "./DemoEvaluationPage";

/** 指标列定义；`key` 必须与后端 `METRIC_KEYS` 一致，否则 `?metrics=` 会被拒。
 *
 * Recall 不在可勾选之列：它由后端按仓库当前阈值读时重算（C8），作为固定列展示。
 */
const METRICS: { key: MetricKey; label: string }[] = [
  { key: "auc", label: "AUC" },
  { key: "f1", label: "F1" },
  { key: "precision", label: "Precision" },
  { key: "mcc", label: "MCC" },
  { key: "recall_at_20pct_loc", label: "Recall@20%LOC" },
  { key: "popt", label: "Popt" },
];

const MODEL_ORDER = [
  "logistic",
  "random_forest",
  "xgboost",
  "naive_bayes",
  "dnn",
  "lstm",
  "cnn",
  "transformer",
];
const CLASSIC_MODEL_TYPES = new Set(MODEL_ORDER.slice(0, 4));

function repoLabel(repo: Repository): string {
  return repo.url.replace(/^https?:\/\/github\.com\//, "");
}

function metric(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toFixed(3);
}

function byAucDesc(left: ModelRun, right: ModelRun): number {
  const aucDifference = (right.auc ?? -1) - (left.auc ?? -1);
  if (aucDifference !== 0) return aucDifference;
  return (right.trained_at ?? "").localeCompare(left.trained_at ?? "") || right.id - left.id;
}

/** 模型来源：无归属仓库是全局模型，其余都是本仓库训练出来的。 */
function scopeOf(model: ModelRun): "repo" | "global" {
  return model.repository_id === null || model.repository_id === undefined
    ? "global"
    : "repo";
}

function featureSetLabel(value: string): string {
  if (value === "kamei14") return "仅专家特征";
  if (value === "kamei14+semantic") return "专家 + 语义";
  return value;
}

function modelOrderIndex(modelType: string): number {
  const index = MODEL_ORDER.indexOf(modelType);
  return index === -1 ? MODEL_ORDER.length : index;
}

function featureSetOrder(value: string): number {
  return value === "kamei14" ? 0 : value === "kamei14+semantic" ? 1 : 2;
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

  useEffect(() => {
    fetchRepositories(1, 100)
      .then((page) => setRepositories(page.items))
      .catch((cause) => setError(asApiError(cause).message));
  }, []);

  /** 拉取本仓库模型与全局兜底模型；F1 / Precision / Recall 由后端按当前阈值实时重算（C8）。 */
  const loadModels = (repositoryId: number, keys: MetricKey[] = visibleMetrics) =>
    fetchModels(keys)
      .then((data) =>
        setModels(
          data.items.filter(
            (item) => item.repository_id === repositoryId || item.repository_id == null,
          ),
        ),
      )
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

  // 勾选的指标变化时只拉需要的列；模型清单同时包含本仓库模型与全局兜底模型
  useEffect(() => {
    if (repo === null) return;
    void loadModels(repo, visibleMetrics);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repo, visibleMetrics]);

  /**
   * 每次训练都会追加 8 条模型记录，对比训练再追加 16 条；评估页过去把所有历史
   * 平铺出来，导致同一算法重复出现多次。默认按「算法 × 特征集」只保留最新一条，
   * 完整历史仍可由开关展开。
   */
  const filteredModels = useMemo(
    () =>
      models.filter((model) => {
        const categoryMatches =
          algorithmCategory === "all" ||
          (algorithmCategory === "classic"
            ? CLASSIC_MODEL_TYPES.has(model.model_type)
            : !CLASSIC_MODEL_TYPES.has(model.model_type));
        const featureSetMatches =
          featureSetFilter === "all" || model.feature_set === featureSetFilter;
        return categoryMatches && featureSetMatches;
      }),
    [models, algorithmCategory, featureSetFilter],
  );

  const latestModels = useMemo(() => {
    const latest = new Map<string, ModelRun>();
    for (const model of filteredModels) {
      const key = `${model.repository_id ?? "global"}:${model.model_type}:${model.feature_set}`;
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
    return [...latest.values()].sort(byAucDesc);
  }, [filteredModels]);

  const displayModels = useMemo(
    () => (showHistory ? [...filteredModels].sort(byAucDesc) : latestModels),
    [filteredModels, latestModels, showHistory],
  );
  const hiddenHistoryCount = filteredModels.length - latestModels.length;

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        width: 220,
        sorter: (left: ModelRun, right: ModelRun) =>
          left.name.localeCompare(right.name),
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
          <Tag color={scopeOf(row) === "global" ? "blue" : undefined}>
            {describeModelScope(scopeOf(row), row.repository_id)}
          </Tag>
        ),
      },
      ...METRICS.filter((item) => visibleMetrics.includes(item.key)).map((item) => ({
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
        render: (_: unknown, row: ModelRun) => metric(row[item.key] as number | null),
      })),
      {
        // 与 Recall@20%LOC 区分：这一列按缺陷阈值判定正类（C8），随阈值变化
        title: "Recall（阈值）",
        key: "recall",
        width: 120,
        render: (_: unknown, row: ModelRun) => metric(row.recall),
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
      setNote(
        `已保存阈值 ${threshold.toFixed(2)}，重算 ${result.regraded} 条既有预测的结论，模型指标已按新阈值更新`,
      );
      // 指标是后端按新阈值实时重算的，这里必须重新拉一次才能看到变化
      await loadModels(repo, visibleMetrics);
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
          F1 / Precision / Recall / MCC 由后端按这组模型的评估阈值实时重算，改阈值后自动刷新；
          AUC 只依赖概率排序，不随阈值变化；本变更之前训练的模型没有留存测试集打分，
          显示训练时的 0.50 口径值。
        </p>
      </SectionCard>

      <SectionCard
        title="模型指标"
        description={
          showHistory
            ? `全部历史模型，共 ${filteredModels.length} 条，按 AUC 降序`
            : `每个算法 × 特征集只显示最新一条${hiddenHistoryCount > 0 ? `，已隐藏 ${hiddenHistoryCount} 条历史记录` : ""}`
        }
      >
        {repo === null ? (
          <DataState
            kind="empty"
            title="先选择仓库"
            message="选择仓库后展示该仓库已训练模型的评估指标。"
          />
        ) : (
          <>
            <div className="metric-filter" aria-label="筛选模型">
              <span className="filter-label">算法类别</span>
              <Segmented
                size="small"
                value={algorithmCategory}
                onChange={(value) =>
                  setAlgorithmCategory(value as "all" | "classic" | "deep")
                }
                options={[
                  { value: "all", label: "全部" },
                  { value: "classic", label: "经典机器学习" },
                  { value: "deep", label: "深度学习" },
                ]}
              />
              <span className="filter-label">特征集</span>
              <Segmented
                size="small"
                value={featureSetFilter}
                onChange={(value) =>
                  setFeatureSetFilter(
                    value as "all" | "kamei14" | "kamei14+semantic",
                  )
                }
                options={[
                  { value: "all", label: "全部" },
                  { value: "kamei14", label: "仅专家" },
                  { value: "kamei14+semantic", label: "专家 + 语义" },
                ]}
              />
            </div>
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
              <label className="filter-check" style={{ marginLeft: "auto" }}>
                <Switch
                  size="small"
                  checked={showHistory}
                  onChange={setShowHistory}
                  aria-label="显示历史全部模型"
                />
                <span className="muted">显示历史全部模型</span>
              </label>
            </div>
            <Table<ModelRun>
              rowKey="id"
              size="small"
              dataSource={displayModels}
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
