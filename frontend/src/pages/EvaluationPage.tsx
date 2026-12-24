import { App as AntApp, Button, Modal, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  ALL_METRIC_KEYS,
  deleteModel,
  describeModelScope,
  evaluateModel,
  fetchModels,
  modelLabel,
} from "../api/models";
import type { MetricKey, ModelRun } from "../api/models";
import {
  fetchRepositories,
  fetchRepository,
  saveAccountThreshold,
  updateThreshold,
} from "../api/repositories";
import type { Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { HelpTip, LabelWithTip } from "../components/HelpTip";
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { ModelFilterToolbar } from "../components/model/ModelFilterToolbar";
import type { ModelSourceKind } from "../components/model/ModelFilterToolbar";
import { MultiModelCompareCard } from "../components/model/ModelInsightCards";
import { ThresholdPanel } from "../components/ThresholdPanel";
import { setConsoleState, useConsoleState } from "../state/consoleState";
import {
  CLASSIC_MODEL_TYPES,
  compareModelsByDefault,
  featureSetOrder,
  modelOrderIndex,
} from "../utils/modelOrder";
import {
  MODEL_METRIC_COLUMNS,
  metricText,
  modelDisplayName,
} from "../utils/modelTable";
import { featureSetLabel as featureSetLabelShared } from "../utils/featureSet";
import { findLatestBatch, isFromLatestBatch } from "../utils/modelBatch";
import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
} from "../utils/repositoryLabel";
import type { ModelScope } from "../api/types";
import { DEFECT_THRESHOLD } from "../utils/risk";
import { DemoEvaluationPage } from "./DemoEvaluationPage";
import { useAutoRefresh, notifyDataChanged } from "../hooks/useAutoRefresh";
import { formatDateTime } from "../utils/format";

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

/**
 * 模型评估页。
 *
 * 这一页同时承担原来的「模型管理」职责：**删除与设为生效都在这里做**。
 * 合并的原因是那边的实际用途只剩「删掉不要的模型」——既然要比 AUC 才知道该删哪个，
 * 就该在同一张表里比完直接删，不必在两个页面之间来回跳。
 *
 * 默认只展示**最近一次训练产出的模型**，并打上「本次训练」标签；
 * 更早的版本收进「显示历史」里。每次训练都会追加 8 条记录，
 * 平铺出来同一算法会重复出现十几次，反而看不出这次训得怎么样。
 */
export function EvaluationPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoEvaluationPage />;
  return <EvaluationPageInner />;
}

function EvaluationPageInner() {
  const { message } = AntApp.useApp();
  const { repo } = useConsoleState();
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [models, setModels] = useState<ModelRun[]>([]);
  const [visibleMetrics, setVisibleMetrics] = useState<MetricKey[]>([...ALL_METRIC_KEYS]);
  const [showHistory, setShowHistory] = useState(false);
  const [algorithmCategory, setAlgorithmCategory] = useState<
    "all" | "classic" | "deep"
  >("all");
  const [featureSetFilter, setFeatureSetFilter] = useState<
    "all" | "kamei14" | "semantic" | "kamei14+semantic"
  >("all");
  const [threshold, setThreshold] = useState<number>(DEFECT_THRESHOLD);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<number[]>([]);
  /** 模型来源：仓库模型 / 全局模型 / 数据集模型，配合右侧下拉选择具体仓库或数据集。 */
  const [sourceKind, setSourceKind] = useState<ModelSourceKind>("repo");
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetKey, setDatasetKey] = useState<string | null>(null);
  /** 待删除的模型；删除是不可逆操作，统一走确认弹窗。 */
  const [pendingDelete, setPendingDelete] = useState<ModelRun | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);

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

  /**
   * 正在评估的模型 id 集合。
   *
   * 用集合而不是单个 id：批量评估时会有多条同时转圈，
   * 只记一个会让其余行看起来没反应。
   */
  const [evaluating, setEvaluating] = useState<number[]>([]);
  const [batchEvaluating, setBatchEvaluating] = useState(false);

  /**
   * 评估一个模型。
   *
   * 训练只产出模型，不算指标；这一步是用户显式确认「我要看这个模型的表现」。
   * 评估按仓库当前缺陷阈值算，所以调过阈值后重新评估会得到新数字。
   */
  const handleEvaluate = async (modelId: number) => {
    setEvaluating((current) => [...current, modelId]);
    try {
      const result = await evaluateModel(modelId);
      const auc = result.metrics.auc;
      message.success(
        `评估完成：${result.samples} 条测试样本，阈值 ${result.threshold.toFixed(2)}` +
          (auc === null || auc === undefined ? "" : `，AUC ${auc.toFixed(3)}`),
      );
      await loadModels();
    } catch (cause) {
      message.error(asApiError(cause).message);
    } finally {
      setEvaluating((current) => current.filter((id) => id !== modelId));
    }
  };

  /** 一次拉全量模型，来源、算法与特征集的筛选都在前端做，勾选指标只裁剪列。 */
  const loadModels = useCallback(
    () =>
      fetchModels()
        .then((data) => setModels(data.items))
        .catch((cause) => setError(asApiError(cause).message)),
    [],
  );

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
  }, [repo, loadModels]);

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

  /**
   * 最近一次训练是哪一批。判定口径与预测页共用，见 `utils/modelBatch`。
   * 评估页的范围是「当前筛选下的模型」，所以把 filteredModels 传进去。
   */
  const latestTraining = useMemo(() => findLatestBatch(filteredModels), [filteredModels]);

  const isLatest = useCallback(
    (model: ModelRun) => isFromLatestBatch(model, latestTraining),
    [latestTraining],
  );

  const latestModels = useMemo(
    () => filteredModels.filter((model) => isLatest(model)).sort(compareModelsByDefault),
    [filteredModels, isLatest],
  );
  const historyModels = useMemo(
    () => filteredModels.filter((model) => !isLatest(model)).sort(compareModelsByDefault),
    [filteredModels, isLatest],
  );

  /**
   * 默认只给「本次训练」的模型，其余收进历史。
   * 若当前筛选下没有本次训练的模型（比如在看别的仓库），则退回全部，
   * 否则页面会空成一片，让人以为模型丢了。
   */
  const displayModels = useMemo(() => {
    if (showHistory) return [...filteredModels].sort(compareModelsByDefault);
    if (latestModels.length > 0) return latestModels;
    return [...filteredModels].sort(compareModelsByDefault);
  }, [filteredModels, latestModels, showHistory]);

  const hiddenHistoryCount = showHistory ? 0 : historyModels.length;

  /**
   * 批量评估当前勾选的模型（仅限当前筛选下可见的行）。
   *
   * 每个模型仍走同一个评估接口，只是并发提交并一次性刷新列表；
   * 部分失败时保留勾选，方便直接重试失败项，全部成功则清空勾选。
   */
  const handleBatchEvaluate = async () => {
    const targets = displayModels.filter((model) => selected.includes(model.id));
    if (targets.length === 0 || batchEvaluating) return;
    const ids = targets.map((model) => model.id);
    setBatchEvaluating(true);
    setEvaluating((current) => [...new Set([...current, ...ids])]);
    try {
      const results = await Promise.allSettled(
        targets.map((model) => evaluateModel(model.id)),
      );
      const succeeded = results.filter((item) => item.status === "fulfilled").length;
      const failed = results.filter(
        (item): item is PromiseRejectedResult => item.status === "rejected",
      );
      if (succeeded > 0) {
        message.success(`批量评估完成：${succeeded} 个模型`);
      }
      if (failed.length > 0) {
        message.error(
          `${failed.length} 个模型评估失败：${asApiError(failed[0].reason).message}`,
        );
      }
      await loadModels();
      if (failed.length === 0) setSelected([]);
    } finally {
      setEvaluating((current) => current.filter((id) => !ids.includes(id)));
      setBatchEvaluating(false);
    }
  };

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

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(pendingDelete.id);
    setError(null);
    try {
      await deleteModel(pendingDelete.id);
      message.success("模型及其预测结果已删除");
      setPendingDelete(null);
      notifyDataChanged();
      await loadModels();
    } catch (cause) {
      // 删除失败时把后端原因摆在弹窗里的错误提示中
      setError(asApiError(cause).message);
    } finally {
      setDeleting(null);
    }
  };

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      {
        title: (
          <LabelWithTip label="模型" title="这些模型分别怎么用">
            <p>
              <strong>用哪个模型预测，由你在预测页选择</strong>，不需要在这里指定。
              跑完预测之后，风险提交列表、提交详情、趋势与导出都跟着那次预测用的模型走。
            </p>
            <p>
              标了<strong>最优</strong>的那条，是评估后同算法同特征集里 AUC 最高的一条；
              刚训练完还没评估时，本批会先挑一个标<strong>默认</strong>，
              让预测页有东西可选。它只在两个时候派上用场：
              预测页还没选模型时默认选中它；某个仓库还没跑过任何预测时，先用它兜底。
            </p>
            <p>
              标记会随训练和评估自动移动。下次训练产出的模型更好，或者你评估完一批模型，
              标记就换到更优的那条上，这属于正常现象。
            </p>
          </LabelWithTip>
        ),
        dataIndex: "name",
        // 名称列只管名称：标签挪到独立的「标记」列。
        // 挤在一列时两个标签吃掉一半宽度，名字被压成「逻辑回归 …」，
        // 而这个名字正是用户用来区分模型的唯一信息。
        width: 200,
        sorter: compareModelsByDefault,
        render: (_: unknown, row: ModelRun) => (
          <span className="model-name">
            <strong title={modelDisplayName(row)}>{modelDisplayName(row)}</strong>
          </span>
        ),
      },
      {
        // 原来这列直接把 model_type 再写一遍，而名称里已经含算法名
        // （「逻辑回归 · 73d0988」），等于同一个词出现两次。
        // 改成专放标记：本次训练 / 最优。
        title: "标记",
        key: "badges",
        width: 150,
        render: (_: unknown, row: ModelRun) => (
          <span className="model-badges">
            {isLatest(row) && (
              <Tag color="green" className="model-latest-tag">
                本次训练
              </Tag>
            )}
            {row.is_active &&
              // 「生效」现在有两种来源，不能都叫「最优」：
              // 训练刚结束时只是挑了一个默认的（还没指标，谈不上最优），
              // 评估后按 AUC 选出来的才配叫最优。
              (row.evaluated_at ? (
                <Tag
                  color="blue"
                  title="同算法同特征集里 AUC 最高的一条，由评估自动选出"
                >
                  最优
                </Tag>
              ) : (
                <Tag
                  color="blue"
                  title="训练完先指定它当默认，还没评估过；评估后会按 AUC 重新选出最优"
                >
                  默认
                </Tag>
              ))}
            {!isLatest(row) && !row.is_active && <span className="muted">—</span>}
          </span>
        ),
      },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 130,
        sorter: (left: ModelRun, right: ModelRun) =>
          modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type),
        render: (type: string) => modelLabel(type),
      },
      {
        title: "特征集",
        dataIndex: "feature_set",
        width: 170,
        sorter: (left: ModelRun, right: ModelRun) =>
          featureSetOrder(left.feature_set) - featureSetOrder(right.feature_set),
        render: (value: string) => <Tag>{featureSetLabelShared(value)}</Tag>,
      },
      {
        title: "训练时间",
        dataIndex: "trained_at",
        width: 140,
        align: "center" as const,
        sorter: (left: ModelRun, right: ModelRun) =>
          (left.trained_at ?? "").localeCompare(right.trained_at ?? ""),
        render: (value: string | null) => (value ? formatDateTime(value) : "—"),
      },
      {
        title: "来源",
        key: "scope",
        width: 120,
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
        title: (
          <span className="feature-col-head">
            {item.label}
            <HelpTip title={item.label}>
              <p>{item.hint}</p>
            </HelpTip>
          </span>
        ),
        key: item.key,
        width: 108,
        sorter: (left: ModelRun, right: ModelRun) => {
          const leftValue = left[item.key] as number | null;
          const rightValue = right[item.key] as number | null;
          if (leftValue === null && rightValue === null) return 0;
          if (leftValue === null) return 1;
          if (rightValue === null) return -1;
          return leftValue - rightValue;
        },
        render: (_: unknown, row: ModelRun) => {
          // 未评估时整行指标都是空的。直接显示「—」会和「评估了但算不出来」
          // 混在一起，用户不知道该不该点评估。
          if (!row.evaluated_at) {
            return <span className="muted">待评估</span>;
          }
          return metricText(row[item.key] as number | null);
        },
      })),
      {
        title: (
          <span className="feature-col-head">
            Recall（阈值）
            <HelpTip title="口径与 Recall@20%LOC 不同">
              <p>这一列按当前缺陷阈值判定正类，概率达到阈值算有缺陷。</p>
              <p>Recall@20%LOC 是 effort-aware 口径，按审查前 20% 代码行计算，两者不要混着看。</p>
            </HelpTip>
          </span>
        ),
        key: "recall",
        width: 120,
        render: (_: unknown, row: ModelRun) =>
          row.evaluated_at ? metricText(row.recall) : <span className="muted">待评估</span>,
      },
      {
        title: "操作",
        key: "actions",
        // 两个按钮（开始评估 / 删除）放不进 90px：固定列会按声明宽度裁切，
        // 文字溢出后浮在表格上。给足宽度并允许换行，按钮才排在单元格里。
        width: 156,
        align: "center" as const,
        fixed: "right" as const,
        render: (_: unknown, row: ModelRun) => (
          <div className="row-actions">
            {/* 未评估的模型给「开始评估」；已评估的给「重新评估」——
                调过阈值之后需要重算一遍分类指标 */}
            <Button
              type="link"
              size="small"
              loading={evaluating.includes(row.id)}
              title={
                row.evaluated_at
                  ? "按仓库当前阈值重算指标"
                  : "按仓库当前阈值算出指标并落库"
              }
              onClick={() => void handleEvaluate(row.id)}
            >
              {row.evaluated_at ? "重新评估" : "开始评估"}
            </Button>
            <Button
              type="link"
              size="small"
              danger
              title="同时删除它产生的预测结果"
              onClick={() => setPendingDelete(row)}
            >
              删除
            </Button>
          </div>
        ),
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps -- handleEvaluate 每次渲染重建，但它只读稳定状态
    [repositories, visibleMetrics, isLatest, evaluating],
  );

  const handleSave = async () => {
    if (!(threshold > 0 && threshold < 1)) {
      setError("阈值需满足 0 < 阈值 < 1");
      return;
    }
    const target = repo ?? repositories[0]?.id ?? null;
    setBusy(true);
    setError(null);
    try {
      if (target === null) {
        // 还没有仓库：保存到账号级设置，新建首个仓库时自动继承（U27）
        await saveAccountThreshold({ threshold });
        message.success(`已保存阈值 ${threshold.toFixed(2)}，暂无仓库，新建仓库时自动继承`);
        return;
      }
      const result = await updateThreshold(target, { threshold });
      // 成功用轻提示：横条会一直占着版面，而这条信息看一眼就够
      message.success(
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
      title="模型评估与管理"
      description="比指标、挑模型、删掉不要的，都在这一页完成。"
    >
      <SectionCard
        title={
          <LabelWithTip label="缺陷阈值" title="阈值决定什么">
            <p>
              模型输出的是这条提交引入缺陷的概率，取值 0 到 1。概率达到阈值判为
              <strong>有缺陷</strong>，低于阈值判为<strong>无缺陷</strong>。
            </p>
            <p>
              阈值调低，更多提交被判为有缺陷，漏报少但误报多，审查负担重；
              阈值调高，只报最可疑的，误报少但可能漏掉真问题。
            </p>
            <p>保存后 F1、Precision、Recall、MCC 会按新阈值自动重算。</p>
          </LabelWithTip>
        }
      >
        <ThresholdPanel
          value={threshold}
          onChange={setThreshold}
          saving={busy}
          onSave={() => void handleSave()}
          error={error}
        />
      </SectionCard>

      <SectionCard
        title={
          <LabelWithTip label="模型指标" title="默认只显示本次训练的模型">
            <p>
              每次训练都会新增一批模型记录。默认只展示<strong>最近一次训练</strong>产出的那几个，
              并打上本次训练的标签，方便直接和上一次比。
            </p>
            <p>更早的版本收在显示历史里，需要时再展开。</p>
            <p>
              指标显示为横线表示这次训练没算出该指标，原因通常是样本不足或训练失败。
              排序时它们排在最后，不按 0 参与比较。
            </p>
          </LabelWithTip>
        }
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
            <div className="model-batch-bar">
              <Button
                type="primary"
                size="small"
                disabled={selected.length === 0}
                loading={batchEvaluating}
                onClick={() => void handleBatchEvaluate()}
              >
                批量评估{selected.length > 0 ? `（${selected.length}）` : ""}
              </Button>
              <span className="muted">
                勾选模型后点击，按各模型所属仓库的当前阈值评估并刷新列表。
              </span>
            </div>
            <Table<ModelRun>
              rowKey="id"
              size="small"
              dataSource={displayModels}
              columns={columns}
              pagination={false}
              scroll={{ x: 1400 }}
              locale={{ emptyText: "当前来源下还没有训练过模型" }}
              rowSelection={{
                selectedRowKeys: selected,
                onChange: (keys) => setSelected(keys as number[]),
              }}
            />
            {!showHistory && historyModels.length > 0 && (
              <p className="muted model-history-hint">
                另有 {historyModels.length} 条更早的模型记录已收进历史，勾选上方「显示历史」查看。
              </p>
            )}
          </>
        )}
      </SectionCard>

      {sourceModels.length > 0 && <MultiModelCompareCard models={sourceModels} selected={selected} />}

      <Modal
        open={pendingDelete !== null}
        title={pendingDelete ? `删除模型「${modelDisplayName(pendingDelete)}」？` : "删除模型"}
        okText="确认删除"
        cancelText="取消"
        okButtonProps={{ danger: true }}
        confirmLoading={deleting !== null}
        onOk={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      >
        <p>删除会同时移除该模型记录、模型文件以及它产生的全部预测结果，且无法恢复。</p>
        <p className="muted">
          如果它是标了「最优」的那条，删掉后同算法同特征集里 AUC 最高的另一条会自动接替，
          不需要你手动处理。
        </p>
      </Modal>
    </PageFrame>
  );
}
