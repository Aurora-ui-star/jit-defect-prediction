import {
  Alert,
  App as AntApp,
  Button,
  Checkbox,
  Empty,
  Modal,
  Segmented,
  Select,
  Switch,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  ALL_METRIC_KEYS,
  deleteModel,
  fetchModels,
  modelLabel,
} from "../api/models";
import type { MetricKey, ModelRun } from "../api/models";
import { activateModel } from "../api/training";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { StateHint } from "../components/StateHint";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { DEMO_MODELS } from "../demo/mockConsoleData";
import { formatDateTime } from "../utils/format";

/** 指标列定义：键名与 `GET /models` 的字段一致，顺序即展示顺序。 */
const METRIC_COLUMNS: {
  key: MetricKey;
  label: string;
  hint: string;
  width: number;
}[] = [
  { key: "auc", label: "AUC", hint: "整体排序能力", width: 84 },
  { key: "f1", label: "F1", hint: "精确率与召回率的调和平均", width: 72 },
  {
    key: "precision",
    label: "Precision",
    hint: "判为风险的提交中真正有缺陷的比例",
    width: 104,
  },
  { key: "mcc", label: "MCC", hint: "类别不平衡下更稳健的相关系数", width: 82 },
  {
    key: "recall_at_20pct_loc",
    label: "Recall@20%LOC",
    hint: "effort-aware：审查前 20% 代码行时的召回",
    width: 136,
  },
  {
    key: "popt",
    label: "Popt",
    hint: "effort-aware：与最优排序的差距，越接近 1 越好",
    width: 74,
  },
];

/** 指标格式化：null 显示「—」，不当 0 显示。 */
function metric(value: number | null): string {
  return value === null ? "—" : value.toFixed(3);
}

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

const FEATURE_SET_LABELS: Record<string, string> = {
  kamei14: "仅专家特征",
  "kamei14+semantic": "专家 + 语义",
};

function featureSetLabel(value: string): string {
  return FEATURE_SET_LABELS[value] ?? value;
}

function modelOrderIndex(modelType: string): number {
  const index = MODEL_ORDER.indexOf(modelType);
  return index === -1 ? MODEL_ORDER.length : index;
}

function featureSetOrder(value: string): number {
  return value === "kamei14" ? 0 : value === "kamei14+semantic" ? 1 : 2;
}

function repositoryLabel(repositoryId: number | null | undefined): string {
  return repositoryId == null ? "全局兜底" : `仓库 #${repositoryId}`;
}

interface FeatureSetPair {
  modelType: string;
  expert: ModelRun | null;
  semantic: ModelRun | null;
}

type ComparablePair = FeatureSetPair & {
  expert: ModelRun;
  semantic: ModelRun;
};

function isComparablePair(pair: FeatureSetPair): pair is ComparablePair {
  return pair.expert !== null && pair.semantic !== null;
}

/** 同一算法同一特征集可能训练多次，只取最新一条，避免把历史记录混进对照。 */
function latestRun(runs: ModelRun[]): ModelRun | null {
  return runs.reduce<ModelRun | null>((latest, run) => {
    if (latest === null) return run;
    const latestTime = latest.trained_at ?? "";
    const runTime = run.trained_at ?? "";
    if (runTime !== latestTime) return runTime > latestTime ? run : latest;
    return run.id > latest.id ? run : latest;
  }, null);
}

/**
 * 按算法配对两类特征集。
 *
 * 需求只要求「同一批模型」在两类特征集上训练，因此这里以 model_type 为配对键；
 * 任一侧缺失也保留该算法，交给界面明确标注「未参与对比」。
 */
function buildFeatureSetPairs(models: ModelRun[]): FeatureSetPair[] {
  const grouped = new Map<string, ModelRun[]>();
  for (const model of models) {
    const runs = grouped.get(model.model_type) ?? [];
    runs.push(model);
    grouped.set(model.model_type, runs);
  }

  return [...grouped.entries()]
    .map(([modelType, runs]) => ({
      modelType,
      expert: latestRun(runs.filter((run) => run.feature_set === "kamei14")),
      semantic: latestRun(
        runs.filter((run) => run.feature_set === "kamei14+semantic"),
      ),
    }))
    .sort((left, right) => {
      const leftIndex = MODEL_ORDER.indexOf(left.modelType);
      const rightIndex = MODEL_ORDER.indexOf(right.modelType);
      if (leftIndex === -1 && rightIndex === -1) {
        return left.modelType.localeCompare(right.modelType);
      }
      if (leftIndex === -1) return 1;
      if (rightIndex === -1) return -1;
      return leftIndex - rightIndex;
    });
}

type DeltaTone = "up" | "down" | "flat" | "none";

function deltaMeta(delta: number | null): { text: string; tone: DeltaTone } {
  if (delta === null) return { text: "—", tone: "none" };
  if (Math.abs(delta) < 0.0005) return { text: "持平", tone: "flat" };
  return {
    text: `${delta > 0 ? "+" : ""}${delta.toFixed(3)}`,
    tone: delta > 0 ? "up" : "down",
  };
}

interface ModelManagementPageProps {
  /** 前往训练页的入口；未提供时只显示文字提示 */
  onGoTraining?: () => void;
}

/**
 * 模型管理页（九宫格 ①「已训练模型」+ ④「多算法对比」）。
 *
 * 这一页**不新增任何后端接口**——`GET /models` 一直在，只是前端从没调用过。
 * 契约见 `openspec/changes/add-model-management/design.md`。
 *
 * 删除按钮故意做成「禁用 + 说明」而不是隐藏：九宫格验收会逐格点过去，
 * 完全隐藏会显得这一格缺功能；禁用加说明比隐藏诚实，也避免出现点了没反应的按钮。
 */
export function ModelManagementPage({
  onGoTraining,
}: ModelManagementPageProps) {
  const { message } = AntApp.useApp();
  const { demo, repo } = useConsoleState();
  const [models, setModels] = useState<ModelRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [activating, setActivating] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ModelRun | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [repositoryFilter, setRepositoryFilter] = useState<string>(
    repo === null ? "all" : String(repo),
  );
  const [algorithmCategory, setAlgorithmCategory] = useState<
    "all" | "classic" | "deep"
  >("all");
  const [featureSetFilter, setFeatureSetFilter] = useState<
    "all" | "kamei14" | "kamei14+semantic"
  >("all");
  // 勾选显示的指标列；默认全选，去勾选后表格与对比区只保留勾选的列。
  const [visibleMetrics, setVisibleMetrics] = useState<MetricKey[]>([
    ...ALL_METRIC_KEYS,
  ]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    if (demo) {
      setModels(DEMO_MODELS);
      setLoading(false);
      return;
    }
    try {
      const data = await fetchModels();
      setModels(data.items);
    } catch (cause) {
      setError(asApiError(cause).message);
      setModels([]);
    } finally {
      setLoading(false);
    }
  }, [demo]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setRepositoryFilter(repo === null ? "all" : String(repo));
  }, [repo]);

  const handleActivate = async (modelRunId: number) => {
    if (demo) {
      setModels((current) =>
        current.map((model) => ({
          ...model,
          is_active: model.id === modelRunId,
        })),
      );
      message.success("演示模式：仅在前端切换默认模型");
      return;
    }
    setActivating(modelRunId);
    setError(null);
    try {
      await activateModel(modelRunId);
      message.success("默认模型已切换");
      // 生效标记是全局唯一的，重新拉清单比本地打补丁更可靠
      await load();
    } catch (cause) {
      // 失败时不动界面上的生效标记：先改界面再失败会让人以为切成功了
      setError(asApiError(cause).message);
    } finally {
      setActivating(null);
    }
  };

  const handleDelete = (model: ModelRun) => {
    if (model.is_active) {
      message.warning("当前默认模型不能直接删除，请先把其他模型设为默认");
      return;
    }
    setPendingDelete(model);
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    if (demo) {
      setModels((current) =>
        current.filter((model) => model.id !== pendingDelete.id),
      );
      setPendingDelete(null);
      message.success("演示模式：模型已从前端样例清单移除");
      return;
    }
    setDeleting(pendingDelete.id);
    setError(null);
    try {
      await deleteModel(pendingDelete.id);
      message.success("模型及其预测结果已删除");
      setPendingDelete(null);
      await load();
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setDeleting(null);
    }
  };

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        width: 220,
        fixed: "left",
        className: "model-name-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          left.name.localeCompare(right.name),
        render: (name: string, row) => (
          <span className="model-name">
            <strong>{name}</strong>
            {row.is_active && <Tag color="blue">默认</Tag>}
          </span>
        ),
      },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 140,
        className: "model-algorithm-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type),
        render: (type: string) => modelLabel(type),
      },
      {
        title: "特征集",
        dataIndex: "feature_set",
        width: 160,
        className: "model-feature-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          featureSetOrder(left.feature_set) - featureSetOrder(right.feature_set),
        render: (value: string) => featureSetLabel(value),
      },
      {
        title: "所属仓库",
        dataIndex: "repository_id",
        width: 120,
        sorter: (left: ModelRun, right: ModelRun) =>
          (left.repository_id ?? 0) - (right.repository_id ?? 0),
        render: (value: number | null | undefined) => repositoryLabel(value),
      },
      {
        title: "训练时间",
        dataIndex: "trained_at",
        width: 132,
        align: "center" as const,
        className: "time-cell model-time-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          (left.trained_at ?? "").localeCompare(right.trained_at ?? ""),
        render: (value: string | null) => (value ? formatDateTime(value) : "—"),
      },
      ...METRIC_COLUMNS.filter((column) =>
        visibleMetrics.includes(column.key),
      ).map((column) => ({
        title: column.label,
        key: column.key,
        width: column.width,
        align: "right" as const,
        className: "num-cell",
        // 排序在前端做：模型数量是个位到几十的量级，不值得为此改接口
        sorter: (a: ModelRun, b: ModelRun) => {
          const left = a[column.key];
          const right = b[column.key];
          if (left === null && right === null) return 0;
          if (left === null) return 1;
          if (right === null) return -1;
          return left - right;
        },
        render: (_: unknown, row: ModelRun) => metric(row[column.key]),
      })),
      {
        title: "操作",
        key: "actions",
        width: 170,
        align: "center" as const,
        fixed: "right",
        className: "model-action-column",
        render: (_: unknown, row: ModelRun) => (
          <span className="model-actions">
            {row.is_active ? (
              <span className="muted">当前默认</span>
            ) : (
              <Button
                size="small"
                type="link"
                loading={activating === row.id}
                onClick={() => void handleActivate(row.id)}
              >
                {row.repository_id == null ? "设为全局默认" : "设为仓库默认"}
              </Button>
            )}
            <Button
              size="small"
              type="link"
              danger
              loading={deleting === row.id}
              disabled={row.is_active}
              title={row.is_active ? "请先切换默认模型" : undefined}
              onClick={() => handleDelete(row)}
            >
              删除
            </Button>
          </span>
        ),
      },
    ],
    // handleActivate 只依赖 activating 与 load；指标列随勾选增删
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [activating, deleting, visibleMetrics],
  );

  /** 对比区：把选中模型按指标横向排开。 */
  const compareRows = useMemo(() => {
    const picked = models.filter((model) => selected.includes(model.id));
    return METRIC_COLUMNS.filter((column) =>
      visibleMetrics.includes(column.key),
    ).map((column) => ({
      key: column.key,
      label: column.label,
      hint: column.hint,
      values: picked.map((model) => ({
        id: model.id,
        name: model.name,
        value: model[column.key],
      })),
    }));
  }, [models, selected, visibleMetrics]);

  // 每次训练都会追加一批模型；模型管理的“全部历史”保留用于删除/追溯，
  // 但默认视图只展示每个算法 × 特征集的最新版本，避免同一算法重复几十行。
  const filteredModels = useMemo(
    () =>
      models.filter((model) => {
        const repositoryMatches =
          repositoryFilter === "all"
            ? true
            : repositoryFilter === "global"
              ? model.repository_id == null
              : model.repository_id === Number(repositoryFilter) ||
                model.repository_id === undefined;
        const categoryMatches =
          algorithmCategory === "all" ||
          (algorithmCategory === "classic"
            ? CLASSIC_MODEL_TYPES.has(model.model_type)
            : !CLASSIC_MODEL_TYPES.has(model.model_type));
        const featureSetMatches =
          featureSetFilter === "all" || model.feature_set === featureSetFilter;
        return repositoryMatches && categoryMatches && featureSetMatches;
      }),
    [models, repositoryFilter, algorithmCategory, featureSetFilter],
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
        (currentTime === previousTime && model.id > previous.id) ||
        model.is_active
      ) {
        latest.set(key, model);
      }
    }
    return [...latest.values()];
  }, [filteredModels]);

  const sortModelsForDisplay = (left: ModelRun, right: ModelRun) => {
    const repository = (left.repository_id ?? 0) - (right.repository_id ?? 0);
    if (repository !== 0) return repository;
    const algorithm = modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type);
    if (algorithm !== 0) return algorithm;
    const featureSet = featureSetOrder(left.feature_set) - featureSetOrder(right.feature_set);
    if (featureSet !== 0) return featureSet;
    return (right.trained_at ?? "").localeCompare(left.trained_at ?? "") || right.id - left.id;
  };
  const displayModels = (showHistory ? filteredModels : latestModels)
    .slice()
    .sort(sortModelsForDisplay);
  const hiddenHistoryCount = filteredModels.length - latestModels.length;

  const repositoryOptions = useMemo(() => {
    const ids = [
      ...new Set(
        models
          .map((model) => model.repository_id)
          .filter((id): id is number => id !== null && id !== undefined),
      ),
    ];
    return [
      { value: "all", label: "全部仓库" },
      ...ids
        .sort((left, right) => left - right)
        .map((id) => ({ value: String(id), label: `仓库 #${id}` })),
    ];
  }, [models]);

  const featureSetPairs = useMemo(
    () => buildFeatureSetPairs(filteredModels),
    [filteredModels],
  );
  const comparablePairs = featureSetPairs.filter(isComparablePair);
  const aucComparable = comparablePairs.filter(
    (pair) => pair.expert.auc !== null && pair.semantic.auc !== null,
  );
  const aucWins = aucComparable.filter((pair) => {
    const expertAuc = pair.expert.auc;
    const semanticAuc = pair.semantic.auc;
    return (
      expertAuc !== null &&
      semanticAuc !== null &&
      semanticAuc > expertAuc
    );
  }).length;
  const singleSidedCount = featureSetPairs.length - comparablePairs.length;
  const activeMetrics = METRIC_COLUMNS.filter((column) =>
    visibleMetrics.includes(column.key),
  );

  const picked = models.filter((model) => selected.includes(model.id));
  const activeCount = models.filter((model) => model.is_active).length;
  const activeModel = models.find((model) => model.is_active) ?? null;

  return (
    <PageFrame
      eyebrow="模型与评估"
      title="模型管理"
      description="查看全部已训练模型及其所属仓库，按指标横向对比，并为仓库或全局设置默认模型。"
      actions={
        !loading && models.length > 0 ? (
          <span className="muted">
            共 {models.length} 个模型 · 当前显示 {displayModels.length} 条 ·{" "}
            {activeCount === 1 ? "1 个默认" : `${activeCount} 个默认`}
          </span>
        ) : undefined
      }
    >
      {error && (
        <Alert
          type="error"
          showIcon
          message={error}
          style={{ marginBottom: 16 }}
        />
      )}

      <SectionCard
        title="模型清单"
        extra={<span className="panel-kicker">① 已训练模型</span>}
      >
        {loading ? (
          <StateHint kind="loading" message="正在读取模型清单…" />
        ) : models.length === 0 ? (
          <Empty description="系统中还没有已训练模型。先接入仓库并完成分析，或前往训练页发起一次训练。">
            <Button
              type="primary"
              onClick={onGoTraining ?? (() => goTo({ view: "training" }))}
            >
              去训练页
            </Button>
          </Empty>
        ) : (
          <>
            <p className="muted" style={{ marginBottom: 12 }}>
              点击任一指标列头可排序；指标为「—」表示该模型尚未评估，排序时统一排在末尾。
            </p>
            <div className="metric-filter" style={{ marginBottom: 12 }}>
              <span className="filter-label">所属仓库</span>
              <Select
                style={{ minWidth: 150 }}
                value={repositoryFilter}
                onChange={(value) => {
                  setRepositoryFilter(value);
                  setConsoleState({
                    repo: value === "all" ? null : Number(value),
                  });
                }}
                options={repositoryOptions}
                aria-label="按仓库筛选模型"
              />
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
            <div className="metric-filter" style={{ marginBottom: 12 }}>
              <span className="muted" style={{ marginRight: 8 }}>
                显示指标：
              </span>
              <Checkbox.Group
                options={METRIC_COLUMNS.map((column) => ({
                  label: column.label,
                  value: column.key,
                }))}
                value={visibleMetrics}
                onChange={(values) => setVisibleMetrics(values as MetricKey[])}
              />
              <label className="filter-check" style={{ marginLeft: "auto" }}>
                <Switch
                  size="small"
                  checked={showHistory}
                  onChange={(checked) => {
                    setShowHistory(checked);
                    setSelected([]);
                  }}
                  aria-label="显示历史全部模型"
                />
                <span className="muted">
                  显示历史全部模型
                  {hiddenHistoryCount > 0 && !showHistory
                    ? `（隐藏 ${hiddenHistoryCount} 条）`
                    : ""}
                </span>
              </label>
            </div>
            <Table<ModelRun>
              rowKey="id"
              className="model-table"
              size="small"
              dataSource={displayModels}
              columns={columns}
              pagination={false}
              tableLayout="fixed"
              scroll={{ x: 1540 }}
              rowSelection={{
                fixed: true,
                selectedRowKeys: selected,
                onChange: (keys) => setSelected(keys as number[]),
              }}
            />
          </>
        )}
      </SectionCard>

      {models.length > 0 && (
        <SectionCard
          title="语义特征增益"
          description="同一算法分别使用「仅专家特征」与「专家 + 语义」训练后的指标对照，用于回答语义特征是否带来增益。"
          extra={<span className="panel-kicker">FEATURE SET A/B</span>}
        >
          <div className="feature-compare-summary">
            <div className="stat-tile">
              <span className="stat-tile-label">可比算法</span>
              <span className="stat-tile-value">{comparablePairs.length}</span>
              <span className="stat-tile-hint">
                共 {featureSetPairs.length} 个算法有模型记录
              </span>
            </div>
            <div className="stat-tile">
              <span className="stat-tile-label">AUC 提升</span>
              <span className="stat-tile-value">
                {aucWins} / {aucComparable.length}
              </span>
              <span className="stat-tile-hint">
                仅统计两侧 AUC 均可用的算法
              </span>
            </div>
            <div className="stat-tile">
              <span className="stat-tile-label">单侧缺失</span>
              <span className="stat-tile-value">{singleSidedCount}</span>
              <span className="stat-tile-hint">
                缺一侧时只展示已有结果，不计算差值
              </span>
            </div>
          </div>

          {comparablePairs.length === 0 && (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 16 }}
              message="当前没有算法同时具备两类特征集记录，只能查看单侧结果。请在训练页用同一批算法分别训练两类特征集。"
            />
          )}

          <div className="feature-compare-meta">
            <span>差值 = 专家 + 语义 − 仅专家；↑ 表示该指标更高。</span>
            <span className="feature-compare-legend">
              <span>
                <i className="feature-compare-dot is-expert" />
                仅专家特征
              </span>
              <span>
                <i className="feature-compare-dot is-semantic" />
                专家 + 语义
              </span>
              <span>
                <i className="feature-compare-dot is-delta" />
                差值
              </span>
            </span>
          </div>

          {activeMetrics.length === 0 ? (
            <p className="muted">
              当前没有勾选任何指标。请在上方「显示指标」中至少选择一个指标。
            </p>
          ) : (
            <div className="feature-compare-grid">
              {featureSetPairs.map((pair) => {
                const both = isComparablePair(pair);
                return (
                  <article
                    className="feature-compare-card"
                    key={pair.modelType}
                    aria-label={`${modelLabel(pair.modelType)} 特征集对比`}
                  >
                    <header className="feature-compare-card-head">
                      <div>
                        <h3 className="feature-compare-card-title">
                          {modelLabel(pair.modelType)} · 特征集对照
                        </h3>
                        <p className="feature-compare-card-note">
                          {both
                            ? "两类特征集均已评估，可直接查看差值"
                            : "仅单侧有模型记录，不计算差值"}
                        </p>
                      </div>
                      <Tag color={both ? "green" : "orange"}>
                        {both ? "可对比" : "单侧"}
                      </Tag>
                    </header>

                    <div className="feature-compare-metrics">
                      {activeMetrics.map((column) => {
                        const left = pair.expert?.[column.key] ?? null;
                        const right = pair.semantic?.[column.key] ?? null;
                        const delta =
                          left !== null && right !== null ? right - left : null;
                        const meta = deltaMeta(delta);
                        return (
                          <div
                            className="feature-compare-metric"
                            key={column.key}
                          >
                            <span className="feature-compare-metric-label">
                              {column.label}
                            </span>
                            <div className="feature-compare-values">
                              <span
                                className="feature-compare-value is-expert"
                                title="仅专家特征"
                              >
                                {metric(left)}
                              </span>
                              <span
                                className="feature-compare-arrow"
                                aria-hidden="true"
                              >
                                →
                              </span>
                              <span
                                className="feature-compare-value is-semantic"
                                title="专家 + 语义"
                              >
                                {metric(right)}
                              </span>
                              <span
                                className={`feature-compare-delta is-${meta.tone}`}
                              >
                                {meta.text}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {!both && (
                      <p className="feature-compare-missing">
                        {pair.expert
                          ? "专家 + 语义：未参与对比，该算法尚无含语义特征集的模型记录。"
                          : "仅专家特征：未参与对比，该算法尚无专家特征集的模型记录。"}
                      </p>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </SectionCard>
      )}

      {models.length > 0 && (
        <SectionCard
          title="多模型对比"
          extra={<span className="panel-kicker">④ 多算法对比</span>}
        >
          {picked.length < 2 ? (
            <p className="muted">
              勾选两个及以上模型即可横向对比；当前已选 {picked.length} 个。
            </p>
          ) : (
            <div className="compare-wrap">
              <table className="compare-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    {picked.map((model) => (
                      <th key={model.id}>
                        {modelLabel(model.model_type)}
                        <span className="compare-sub">{model.name}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {compareRows.map((row) => (
                    <tr key={row.key}>
                      <th scope="row">
                        {row.label}
                        <span className="compare-hint">{row.hint}</span>
                      </th>
                      {row.values.map((item) => (
                        <td key={item.id}>{metric(item.value)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SectionCard>
      )}

      <SectionCard>
        <p className="muted">
          删除模型会连带移除它的预测结果；当前默认模型需要先切换到其他模型。
          训练新模型请前往训练页，本页不重复提供训练表单。
          默认模型用于该仓库没有预测结果时的审查兜底；预测页实际选择的模型会成为该仓库当前的审查模型。
        </p>
      </SectionCard>

      {activeModel && (
        <WorkflowNext
          step="05 · 预测与审查"
          title="默认模型已就绪，进入风险审查"
          description={`当前默认模型：${activeModel.name}。风险列表会优先使用该仓库最近一次预测的模型，并展示 Recall@20%LOC 与 Popt。`}
          actions={
            <>
              <Button type="primary" onClick={() => goTo({ view: "risks" })}>
                查看风险提交
              </Button>
              <Button
                className="soft-button"
                onClick={() => goTo({ view: "training" })}
              >
                继续训练模型
              </Button>
            </>
          }
        />
      )}

      <Modal
        open={pendingDelete !== null}
        title={
          pendingDelete ? `删除模型「${pendingDelete.name}」？` : "删除模型"
        }
        okText="确认删除"
        cancelText="取消"
        okButtonProps={{ danger: true }}
        confirmLoading={deleting !== null}
        onOk={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      >
        <p>
          删除会同时移除该模型记录、模型文件以及它产生的全部预测结果，且无法恢复。
        </p>
      </Modal>
    </PageFrame>
  );
}
