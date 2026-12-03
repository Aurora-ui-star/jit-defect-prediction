import {
  Alert,
  App as AntApp,
  Button,
  InputNumber,
  Modal,
  Slider,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  ALL_METRIC_KEYS,
  deleteModel,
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
import { HelpTip, LabelWithTip } from "../components/HelpTip";
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { ModelFilterToolbar } from "../components/model/ModelFilterToolbar";
import type { ModelSourceKind } from "../components/model/ModelFilterToolbar";
import { MultiModelCompareCard } from "../components/model/ModelInsightCards";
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
  const [note, setNote] = useState<string | null>(null);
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
              标了<strong>最优</strong>的那条，是同算法同特征集里 AUC 最高的一条，
              由训练自动选出，不能手动改。它只在两个时候派上用场：
              预测页还没选模型时默认选中它；某个仓库还没跑过任何预测时，先用它兜底。
            </p>
            <p>
              最优标记会随训练自动移动。下次训练产出的模型更好，标记就换到新模型上，
              这属于正常现象。
            </p>
          </LabelWithTip>
        ),
        dataIndex: "name",
        width: 240,
        sorter: compareModelsByDefault,
        render: (_: unknown, row: ModelRun) => (
          <span className="model-name">
            <strong>{modelDisplayName(row)}</strong>
            {isLatest(row) && (
              <Tag color="green" className="model-latest-tag">
                本次训练
              </Tag>
            )}
            {row.is_active && (
              <Tag color="blue" title="同算法同特征集里 AUC 最高的一条，由训练自动选出">
                最优
              </Tag>
            )}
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
        render: (_: unknown, row: ModelRun) =>
          metricText(row[item.key] as number | null),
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
        render: (_: unknown, row: ModelRun) => metricText(row.recall),
      },
      {
        title: "操作",
        key: "actions",
        width: 90,
        align: "center" as const,
        fixed: "right" as const,
        render: (_: unknown, row: ModelRun) => (
          <div className="row-actions">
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
    [repositories, visibleMetrics, isLatest],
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
        <div className="threshold-panel">
          <div className="threshold-readout">
            <span className="threshold-caption">当前阈值</span>
            <InputNumber
              aria-label="缺陷阈值"
              className="threshold-input"
              min={0.01}
              max={0.99}
              step={0.01}
              precision={2}
              controls={false}
              value={threshold}
              onChange={(v) => setThreshold(Number(v ?? DEFECT_THRESHOLD))}
            />
          </div>
          <div className="threshold-slider">
            <Slider
              ariaLabelForHandle="缺陷阈值滑块"
              min={0.1}
              max={0.9}
              step={0.01}
              value={threshold}
              onChange={setThreshold}
              marks={{ 0.1: "0.10", 0.5: "0.50", 0.9: "0.90" }}
              tooltip={{ formatter: (value) => Number(value).toFixed(2) }}
            />
          </div>
          <Button type="primary" size="large" loading={busy} onClick={() => void handleSave()}>
            保存阈值
          </Button>
        </div>
        {error && (
          <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />
        )}
        {note && (
          <Alert type="success" showIcon message={note} style={{ marginBottom: 12 }} />
        )}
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
