import {
  Alert,
  Button,
  InputNumber,
  Slider,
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
import { ModelFilterToolbar } from "../components/model/ModelFilterToolbar";
import type { ModelSourceFilter } from "../components/model/ModelFilterToolbar";
import { setConsoleState, useConsoleState } from "../state/consoleState";
import {
  CLASSIC_MODEL_TYPES,
  compareModelsByDefault,
  featureSetOrder,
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
import { DEFECT_THRESHOLD } from "../utils/risk";

/** 模型来源：无归属仓库是全局模型，其余都是本仓库训练出来的。 */
function scopeOf(model: ModelRun): "repo" | "global" {
  return model.repository_id === null || model.repository_id === undefined
    ? "global"
    : "repo";
}

/** 评估页（九宫格 ⑥）：设置缺陷阈值，按勾选的指标查看模型评估结果。 */
export function EvaluationPage() {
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
  const [sourceFilter, setSourceFilter] = useState<ModelSourceFilter>("all");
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
        const sourceMatches =
          sourceFilter === "all" ||
          (sourceFilter === "public_dataset"
            ? model.data_source === "public_dataset"
            : sourceFilter === "global"
              ? model.repository_id == null && model.data_source !== "public_dataset"
              : model.repository_id != null);
        return categoryMatches && featureSetMatches && sourceMatches;
      }),
    [models, algorithmCategory, featureSetFilter, sourceFilter],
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

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        width: 200,
        sorter: compareModelsByDefault,
        render: (_: unknown, row: ModelRun) => (
          <strong>{modelDisplayName(row)}</strong>
        ),
      },
      {
        title: "特征集",
        dataIndex: "feature_set",
        width: 140,
        className: "eval-feature-column",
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
        width: 120,
        className: "eval-source-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          scopeOf(left).localeCompare(scopeOf(right)),
        render: (_: unknown, row: ModelRun) =>
          row.data_source === "public_dataset" ? (
            <Tag color="purple">{row.dataset_name ?? "公开数据集"}</Tag>
          ) : (
            <Tag color={scopeOf(row) === "global" ? "blue" : undefined}>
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
        width: 88,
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
    ],
    [repositories, visibleMetrics],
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
        <div className="threshold-layout">
          <div className="threshold-controls">
            <div className="threshold-row">
              <Slider
                ariaLabelForHandle="缺陷阈值滑块"
                min={0.1}
                max={0.9}
                step={0.01}
                value={threshold}
                onChange={setThreshold}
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
            </div>
            {error && <Alert type="error" showIcon message={error} />}
            {note && <Alert type="success" showIcon message={note} />}
          </div>
          <div className="threshold-summary">
            <span className="threshold-summary-label">当前判定线</span>
            <strong>{threshold.toFixed(2)}</strong>
            <p>概率达到该值判为「有缺陷」，保存后立即重算既有预测与分类指标。</p>
            <div className="threshold-summary-facts">
              <span>影响 F1 / Precision / Recall / MCC</span>
              <span>AUC 不随阈值变化</span>
            </div>
          </div>
        </div>
        <p className="muted threshold-note">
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
            ? `全部历史模型，共 ${filteredModels.length} 条，按算法顺序排列`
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
            <ModelFilterToolbar
              repositoryOptions={repositoryOptions}
              repositoryValue={repo === null ? undefined : String(repo)}
              repositoryLabel="当前仓库"
              onRepositoryChange={(value) =>
                setConsoleState({ repo: Number(value) })
              }
              algorithmCategory={algorithmCategory}
              onAlgorithmCategoryChange={setAlgorithmCategory}
              featureSetFilter={featureSetFilter}
              onFeatureSetFilterChange={setFeatureSetFilter}
              sourceFilter={sourceFilter}
              onSourceFilterChange={setSourceFilter}
              visibleMetrics={visibleMetrics}
              onVisibleMetricsChange={setVisibleMetrics}
              showHistory={showHistory}
              onShowHistoryChange={setShowHistory}
              hiddenHistoryCount={hiddenHistoryCount}
              onReset={() => {
                setAlgorithmCategory("all");
                setFeatureSetFilter("all");
                setSourceFilter("all");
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
              scroll={{ x: 980 }}
              locale={{ emptyText: "该仓库还没有训练过模型" }}
            />
          </>
        )}
      </SectionCard>
    </PageFrame>
  );
}
