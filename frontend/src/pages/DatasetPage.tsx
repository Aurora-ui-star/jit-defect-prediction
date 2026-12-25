import {
  Alert,
  App as AntApp,
  Button,
  Checkbox,
  Empty,
  Modal,
  Select,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import type { ReactNode } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { asApiError } from "../api/client";
import {
  fetchFeatureDistribution,
  fetchLabelStats,
  fetchSampleStats,
  fetchSamples,
  exportSamples,
  runCleaning,
} from "../api/samples";
import type {
  CleaningResult,
  CleaningStep,
  FeatureDistribution,
  FeatureSet,
  LabelStats,
  SampleItem,
  SamplePage,
  SampleStats,
} from "../api/samples";
import { DistributionCompare } from "../components/charts/DistributionCompare";
import { LabelRateChart, LabelRateTip } from "../components/charts/LabelRateChart";
import { PublicDatasetManager } from "../components/PublicDatasetManager";
import { FilterBar } from "../components/console/FilterBar";
import { PageFrame } from "../components/console/PageFrame";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import { StateHint } from "../components/StateHint";
import { TablePagination } from "../components/TablePagination";
import { FEATURE_META } from "../utils/features";
import { FEATURE_SET_CHOICES, featureSetChoicesFor } from "../utils/featureSet";
import { FEATURE_SCROLL_WIDTH, featureColumns } from "../components/FeatureColumns";
import { HelpTip, LabelWithTip } from "../components/HelpTip";
import { formatAuthor, formatDateTime } from "../utils/format";
import { sanitizeFilename, saveBlob } from "../utils/download";
import { usePersistedSetting } from "../hooks/usePersistedSetting";
import { useAutoRefresh } from "../hooks/useAutoRefresh";

/** 每页条数，与后端分页约定一致。 */
const PAGE_SIZE = 20;

/** 页面上可选的清洗步骤；顺序即展示顺序。 */
const CLEANING_STEPS: { value: CleaningStep; label: string; hint: string }[] = [
  { value: "dedupe", label: "去除重复样本", hint: "当前特征集下特征取值完全相同的提交视为重复" },
  { value: "drop_missing", label: "处理缺失特征", hint: "特征取不到的样本不再以 0 顶替，单独处理" },
  {
    value: "resolve_inconsistent",
    label: "处理不一致标注",
    hint: "当前特征集下特征取值完全相同、标注却相反的样本（标签噪声），整组排除",
  },
];

interface CleaningDraft {
  steps: CleaningStep[];
  feature: string;
}

const DEFAULT_CLEANING_DRAFT: CleaningDraft = {
  steps: [],
  feature: "f7_lt",
};

/** 标签的三态展示：「未标注」不能被显示成「非缺陷」。 */
function LabelTag({ label }: { label: boolean | null }) {
  if (label === null) return <Tag>未标注</Tag>;
  if (label) return <Tag color="red">缺陷</Tag>;
  return <Tag color="green">非缺陷</Tag>;
}

/** 百分比格式化；null 显示「—」而不是 0%。 */
function formatRate(rate: number | null): string {
  return rate === null ? "—" : `${(rate * 100).toFixed(1)}%`;
}

/**
 * 统计数字卡片。
 *
 * `tip` 用来放「这个数字怎么算的」。这页四个数字都容易被误读
 * （尤其是「正例率」——分母是已标注数而不是样本总数），
 * 但一条条写成灰色小字会把页面变成说明书，所以统一收进问号里。
 */
function StatTile({
  label,
  value,
  hint,
  tip,
}: {
  label: string;
  value: string;
  hint?: string;
  tip?: ReactNode;
}) {
  return (
    <div className="stat-tile ui-kpi">
      <span className="stat-tile-label ui-kpi-label">
        {label}
        {tip && <HelpTip title={label}>{tip}</HelpTip>}
      </span>
      <strong className="stat-tile-value ui-kpi-value">{value}</strong>
      {hint && <span className="stat-tile-hint ui-kpi-hint">{hint}</span>}
    </div>
  );
}

/**
 * 数据集页（九宫格 ②③）。
 *
 * 一页四件事：看样本、看统计、跑清洗并对比前后、查标注溯源。
 * 契约见 `openspec/changes/add-dataset-console/design.md`。
 */
export function DatasetPage() {
  const { message } = AntApp.useApp();
  // 仓库与特征集都来自 URL：从数据集页切到训练页再切回来，选择的仓库还在，
  // 这正是九宫格 ① 要求的「重开后自动填充用户已做的设置」
  const consoleState = useConsoleState();
  const repositoryId = consoleState.repo;
  const { items: repositories, reload: reloadRepositories } = useRepositories();

  const [mode, setMode] = useState<"repo" | "public">("repo");

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(PAGE_SIZE);
  const [samples, setSamples] = useState<SamplePage | null>(null);
  const [stats, setStats] = useState<SampleStats | null>(null);
  const [labelStats, setLabelStats] = useState<LabelStats | null>(null);
  const [availableFeatureSets, setAvailableFeatureSets] = useState<FeatureSet[] | null>(null);
  const [selectedFeatureSet, setSelectedFeatureSet] = useState<FeatureSet | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [cleaningDraft, setCleaningDraft] = usePersistedSetting<CleaningDraft>(
    "dataset.cleaning_draft",
    DEFAULT_CLEANING_DRAFT,
  );
  const steps = cleaningDraft.steps;
  const feature = cleaningDraft.feature;
  const [cleaning, setCleaning] = useState<CleaningResult | null>(null);
  const [cleaningError, setCleaningError] = useState<string | null>(null);
  const [cleaningPending, setCleaningPending] = useState(false);

  const [before, setBefore] = useState<FeatureDistribution | null>(null);
  const [after, setAfter] = useState<FeatureDistribution | null>(null);
  const [semanticRow, setSemanticRow] = useState<SampleItem | null>(null);

  const [exporting, setExporting] = useState(false);

  /**
   * 当前仓库，以及它的特征集选项。
   *
   * 默认沿用接入仓库时选的特征集；仓储实际提取了哪些特征集由样本统计探测，
   * 没有提取到的选项才置灰，不再因为只有一档就把整个下拉禁用。
   *
   * 这两个值要定义在 loadSamples 之前——它依赖 featureSet 去拉数据。
   */
  const currentRepository = useMemo(
    () => repositories.find((item) => item.id === repositoryId) ?? null,
    [repositories, repositoryId],
  );
  const featureSetChoices = featureSetChoicesFor(currentRepository?.feature_sets);
  const configuredFeatureSet = (
    featureSetChoices.find((choice) => choice.value === consoleState.featureSet)?.value ??
    featureSetChoices[0]?.value ??
    "kamei14"
  ) as FeatureSet;
  const featureSet = (
    selectedFeatureSet ??
    ((consoleState.featureSet !== "kamei14" &&
      FEATURE_SET_CHOICES.some((choice) => choice.value === consoleState.featureSet) &&
      (availableFeatureSets === null || availableFeatureSets.includes(consoleState.featureSet as FeatureSet)))
      ? consoleState.featureSet
      : availableFeatureSets !== null && !availableFeatureSets.includes(configuredFeatureSet)
        ? (availableFeatureSets[0] ?? configuredFeatureSet)
        : configuredFeatureSet)
  ) as FeatureSet;
  const usesExpert = featureSet !== "semantic";
  const usesSemantic = featureSet !== "kamei14";

  useEffect(() => {
    setSelectedFeatureSet(null);
    if (repositoryId === null) {
      setAvailableFeatureSets(null);
      return;
    }
    let cancelled = false;
    setAvailableFeatureSets(null);
    Promise.all(
      FEATURE_SET_CHOICES.map(async (choice) => {
        try {
          const result = await fetchSampleStats(repositoryId, choice.value);
          return result.total > 0 ? choice.value : null;
        } catch {
          return null;
        }
      }),
    ).then((values) => {
      if (cancelled) return;
      const available = values.filter((value): value is FeatureSet => value !== null);
      if (available.length > 0) {
        setAvailableFeatureSets(available);
        return;
      }
      const configured = featureSetChoicesFor(currentRepository?.feature_sets).map(
        (choice) => choice.value,
      ) as FeatureSet[];
      setAvailableFeatureSets(configured.length > 0 ? configured : ["kamei14"]);
    });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, currentRepository?.feature_sets]);

  const featureSetOptions = FEATURE_SET_CHOICES.map((choice) => ({
    ...choice,
    disabled:
      availableFeatureSets !== null && !availableFeatureSets.includes(choice.value),
  }));

  /** 统计与样本一起刷新，保证「四个数字」与「表格总数」不矛盾。 */
  const loadSamples = useCallback(
    async (targetPage: number) => {
      if (repositoryId === null) return;
      setLoading(true);
      setError(null);
      try {
        const [pageData, statsData] = await Promise.all([
          fetchSamples(repositoryId, {
            page: targetPage,
            size: pageSize,
            featureSet,
          }),
          fetchSampleStats(repositoryId, featureSet),
        ]);
        setSamples(pageData);
        setStats(statsData);
      } catch (cause) {
        setError(asApiError(cause).message);
        setSamples(null);
        setStats(null);
      } finally {
        setLoading(false);
      }
    },
    [repositoryId, featureSet, pageSize],
  );

  // 未选仓库前不发起样本查询（规格：选定后才查询）
  useEffect(() => {
    if (repositoryId === null) return;
    void loadSamples(page);
  }, [repositoryId, page, loadSamples]);

  /** 当前仓库的离线分析状态：解析中要自己轮询，否则用户必须手动刷新才能看到样本。 */
  const analyzing =
    currentRepository?.status === "QUEUED" || currentRepository?.status === "RUNNING";
  const wasAnalyzingRef = useRef(false);

  // 分析中每 5 秒刷新一次仓库状态与样本（提交边解析边入库，数字会一直涨）
  useEffect(() => {
    if (!analyzing || repositoryId === null) return;
    const timer = window.setInterval(() => {
      void reloadRepositories();
      void loadSamples(page);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [analyzing, repositoryId, reloadRepositories, loadSamples, page]);

  // 分析刚结束（DONE / FAILED）时再补一次，保证最后一批提交的样本不落下
  useEffect(() => {
    if (wasAnalyzingRef.current && !analyzing && repositoryId !== null) {
      void loadSamples(page);
    }
    wasAnalyzingRef.current = analyzing;
  }, [analyzing, repositoryId, loadSamples, page]);

  // 训练、预测等操作完成后会广播数据变更；回到本页或窗口重新聚焦时也自动刷新
  useAutoRefresh(() => {
    void reloadRepositories();
    void loadSamples(page);
  });

  // 按年正例率与样本表分开加载：它是概览，不该拖慢主表
  useEffect(() => {
    if (repositoryId === null) {
      setLabelStats(null);
      return;
    }
    fetchLabelStats(repositoryId, "year")
      .then(setLabelStats)
      .catch(() => setLabelStats(null));
  }, [repositoryId]);

  /** 分布对比：两个 stage 都查一次，只有 before 也可用。 */
  const loadDistribution = useCallback(
    async (repositoryIdValue: number, featureKey: string, targetFeatureSet: FeatureSet) => {
      try {
        const [beforeData, afterData] = await Promise.all([
          fetchFeatureDistribution(repositoryIdValue, featureKey, "before", 10, targetFeatureSet),
          fetchFeatureDistribution(repositoryIdValue, featureKey, "after", 10, targetFeatureSet).catch(
            () => null,
          ),
        ]);
        setBefore(beforeData);
        setAfter(afterData);
      } catch {
        setBefore(null);
        setAfter(null);
      }
    },
    [],
  );

  const distributionBins = useMemo(() => {
    const options: { value: string; label: string }[] = [];
    if (usesExpert) {
      options.push(
        ...FEATURE_META.map((meta) => ({
          value: meta.key,
          label: `${meta.short} · ${meta.name}`,
        })),
      );
    }
    if (usesSemantic) {
      for (let index = 0; index < 768; index += 1) {
        options.push({ value: `s${index}`, label: `s${index}` });
      }
    }
    return options;
  }, [usesExpert, usesSemantic]);

  const activeFeature = distributionBins.some((item) => item.value === feature)
    ? feature
    : (distributionBins[0]?.value ?? feature);

  useEffect(() => {
    if (activeFeature !== feature) {
      setCleaningDraft((current) => ({ ...current, feature: activeFeature }));
    }
  }, [activeFeature, feature, setCleaningDraft]);

  useEffect(() => {
    if (repositoryId === null) {
      setBefore(null);
      setAfter(null);
      return;
    }
    void loadDistribution(repositoryId, activeFeature, featureSet);
  }, [repositoryId, activeFeature, featureSet, loadDistribution]);

  /** 切换仓库 / 特征集时把分页与清洗结果复位，避免带着上一个仓库的痕迹。 */
  const handleRepositoryChange = (value: number) => {
    setConsoleState({ repo: value });
    setCleaning(null);
  };

  const handleFeatureSetChange = (value: FeatureSet) => {
    setSelectedFeatureSet(value);
    setConsoleState({ featureSet: value });
    setCleaning(null);
    setSamples(null);
    setStats(null);
    setBefore(null);
    setAfter(null);
    setPage(1);
  };

  const toggleStep = (step: CleaningStep, checked: boolean) => {
    setCleaningDraft((current) => ({
      ...current,
      steps: checked
        ? [...current.steps, step]
        : current.steps.filter((item) => item !== step),
    }));
  };

  const handleCleaning = async () => {
    if (repositoryId === null || steps.length === 0) return;
    setCleaningPending(true);
    setCleaningError(null);
    try {
      const result = await runCleaning(repositoryId, steps, featureSet);
      setCleaning(result);
      await loadSamples(page);
      await loadDistribution(repositoryId, activeFeature, featureSet);
    } catch (cause) {
      setCleaningError(asApiError(cause).message);
    } finally {
      setCleaningPending(false);
    }
  };

  const handleExport = async () => {
    if (repositoryId === null || exporting) return;
    setExporting(true);
    try {
      const result = await exportSamples(repositoryId, featureSet);
      saveBlob(result.blob, sanitizeFilename(result.filename));
      message.success(
        result.rowCount === null
          ? "样本 CSV 已开始下载"
          : `已导出 ${result.rowCount} 条样本`,
      );
    } catch (cause) {
      message.error(`导出失败：${asApiError(cause).message}`);
    } finally {
      setExporting(false);
    }
  };

  /**
   * 样本表：左侧 4 列提交信息 + 右侧 14 维特征直接摊平。
   *
   * 特征不再藏进展开行——这页是做数据质量检查的，值不值得看就在于
   * 「这一页里谁的改动量、熵、经验值明显偏离」，收起来就得逐条点开才能比。
   */
  const columns = useMemo<ColumnsType<SampleItem>>(
    () => [
      {
        title: "提交",
        dataIndex: "commit_hash",
        width: 110,
        fixed: "left" as const,
        render: (hash: string) => <code className="mono">{hash.slice(0, 10)}</code>,
      },
      {
        title: "作者",
        dataIndex: "author",
        width: 110,
        render: (author: string | null) => formatAuthor(author),
      },
      {
        title: "提交时间",
        dataIndex: "committed_at",
        width: 150,
        align: "center" as const,
        render: (value: string) => formatDateTime(value),
      },
      {
        title: "缺陷标签",
        dataIndex: "label",
        width: 96,
        align: "center" as const,
        render: (label: boolean | null) => <LabelTag label={label} />,
      },
      ...(usesExpert ? featureColumns<SampleItem>() : []),
      ...(usesSemantic
        ? [
            {
              title: "代码语义",
              key: "semantic_vector",
              width: 140,
              align: "center" as const,
              render: (_: unknown, row: SampleItem) => {
                if (!row.semantic_vector || row.semantic_vector.length === 0) {
                  return <span className="muted">无语义向量</span>;
                }
                return (
                  <Button
                    type="link"
                    size="small"
                    onClick={() => setSemanticRow(row)}
                  >
                    查看语义向量（{row.semantic_vector.length} 维）
                  </Button>
                );
              },
            } as ColumnsType<SampleItem>[number],
          ]
        : []),
    ],
    [usesExpert, usesSemantic],
  );


  return (
    <PageFrame
        eyebrow="数据接入"
        title="数据集"

        actions={
          mode === "repo" ? (
          <>
            {stats && (
              <span className="muted">
                最近清洗：
                {stats.last_cleaning_at ? formatDateTime(stats.last_cleaning_at) : "从未"}
              </span>
            )}
            <Button
              className="soft-button"
              loading={exporting}
              disabled={repositoryId === null}
              onClick={() => void handleExport()}
            >
              导出样本 CSV
            </Button>
          </>
          ) : undefined
        }
      >

      <div className="dataset-mode-switch">
        <button
          type="button"
          aria-pressed={mode === "repo"}
          className={`training-source-option${mode === "repo" ? " is-active" : ""}`}
          onClick={() => setMode("repo")}
        >
          仓库样本
        </button>
        <button
          type="button"
          aria-pressed={mode === "public"}
          className={`training-source-option${mode === "public" ? " is-active" : ""}`}
          onClick={() => setMode("public")}
        >
          公开数据集
        </button>
      </div>

      {mode === "public" ? (
        <PublicDatasetManager />
      ) : (
        <>

      <SectionCard>
        <FilterBar className="dataset-filter">
          <div className="filter-block">
            <span className="filter-label">仓库</span>
            <Select
              aria-label="仓库"
              style={{ width: "100%" }}
              value={repositoryId ?? undefined}
              placeholder="选择仓库"
              onChange={handleRepositoryChange}
              options={repositories.map((repo) => ({
                value: repo.id,
                label: formatRepositoryLabel(repo),
              }))}
            />
          </div>
          <div className="filter-block">
            <span className="filter-label">
              <LabelWithTip label="特征集" title="这个仓库用什么特征">
                <p>下拉始终可选，只有这个仓库尚未提取出来的特征集才会置灰。</p>
                <p>
                  同一批提交在不同口径下算出的分布不一样。切换后，样本列表、统计、
                  特征分布与清洗都按当前特征集重新查询。
                </p>
              </LabelWithTip>
            </span>
            <Select
              aria-label="特征集"
              style={{ width: "100%" }}
              value={featureSet}
              onChange={(value) => handleFeatureSetChange(value as FeatureSet)}
              options={featureSetOptions}
            />
          </div>
        </FilterBar>
      </SectionCard>

      {error && (
        <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />
      )}

      <div className="stat-row">
        <StatTile
          label="样本总数"
          value={stats ? String(stats.total) : "—"}
          tip={<p>该仓库已经算出特征、可以拿去训练的提交数。</p>}
        />
        <StatTile
          label="已标注"
          value={stats ? String(stats.labeled) : "—"}
          tip={
            <p>
              其中已经通过 SZZ 回溯判定出「是否引入缺陷」的条数。
              剩下的提交还没标注，暂时不能参与训练。
            </p>
          }
        />
        <StatTile
          label="缺陷样本"
          value={stats ? String(stats.defects) : "—"}
          tip={<p>已标注样本里，判定为<strong>引入了缺陷</strong>的提交条数。</p>}
        />
        <StatTile
          label="正例率"
          value={stats ? formatRate(stats.positive_rate) : "—"}
          tip={
            <>
              <p>
                计算公式：<strong>缺陷样本 ÷ 已标注样本</strong>。
              </p>
              <p>
                注意分母是「已标注」而不是「样本总数」——拿总数当分母会把比例算低，
                看起来像是缺陷变少了。
              </p>
              <p>没有任何已标注样本时显示「—」，而不是 0%。</p>
            </>
          }
        />
      </div>

      <SectionCard
        title="样本浏览"
      >
        {repositoryId === null ? (
          <StateHint
            kind="empty"
            message="请先在顶部选择一个仓库。"
            action={
              <Button type="primary" onClick={() => goTo({ view: "repositories" })}>
                去接入仓库
              </Button>
            }
          />
        ) : loading && !samples ? (
          <StateHint kind="loading" message="正在读取样本…" />
        ) : samples && samples.total === 0 ? (
          <Empty description="该仓库尚无样本，需要先完成仓库解析与分析。" />
        ) : (
          <>
            <Table<SampleItem>
              rowKey="commit_hash"
              size="small"
              loading={loading}
              dataSource={samples?.items ?? []}
              columns={columns}
              pagination={false}
              scroll={{ x: FEATURE_SCROLL_WIDTH }}
            />
            {samples && samples.total > pageSize && (
              <TablePagination
                page={page}
                size={pageSize}
                total={samples.total}
                onChangePage={setPage}
                onChangeSize={(next) => {
                  setPageSize(next);
                  setPage(1);
                }}
              />
            )}
          </>
        )}
      </SectionCard>

      <SectionCard
        title="数据清洗"
      >
        <div className="cleaning-form">
          <div className="cleaning-counts" aria-label="可清洗样本统计">
            <span>
              重复样本 <strong>{stats?.duplicates ?? "—"}</strong>
            </span>
            <span>
              缺失特征 <strong>{stats?.missing ?? "—"}</strong>
            </span>
            <span>
              冲突标注 <strong>{stats?.inconsistent ?? "—"}</strong>
            </span>
          </div>
          {CLEANING_STEPS.map((step) => (
            <label className="cleaning-option" key={step.value}>
              <Checkbox
                checked={steps.includes(step.value)}
                onChange={(event) => toggleStep(step.value, event.target.checked)}
              >
                {step.label}
              </Checkbox>
            </label>
          ))}
        </div>

        <div className="cleaning-actions">
          <Button
            type="primary"
            disabled={repositoryId === null || steps.length === 0}
            loading={cleaningPending}
            onClick={() => void handleCleaning()}
          >
            执行清洗
          </Button>
          <span className="muted">
            {steps.length === 0 ? "请至少勾选一项清洗步骤" : `将执行 ${steps.length} 项`}
          </span>
        </div>

        {cleaningError && (
          <Alert type="error" showIcon message={cleaningError} style={{ marginTop: 12 }} />
        )}

        {cleaning && (
          <>
            <div className="cleaning-result" role="status">
              <span>清洗前 {cleaning.before.total} 条（已标注 {cleaning.before.labeled}）</span>
              <span className="cleaning-arrow" aria-hidden="true">
                →
              </span>
              <span>
                清洗后 {cleaning.after.total} 条（已标注 {cleaning.after.labeled}）
              </span>
              {typeof cleaning.after.inconsistent === "number" && (
                <span className="cleaning-conflicts">
                  冲突标注 {cleaning.before.inconsistent ?? 0} → {cleaning.after.inconsistent}
                </span>
              )}
            </div>
            <div className="cleaning-applied" aria-label="本次已执行清洗步骤">
              {cleaning.steps.map((step) => (
                <Tag key={step}>
                  {CLEANING_STEPS.find((item) => item.value === step)?.label ?? step}
                </Tag>
              ))}
            </div>
          </>
        )}

        <div className="distribution-head">
          <span className="filter-label">选择特征查看清洗前后分布</span>
          <Select
            aria-label="分布特征"
            style={{ minWidth: 240 }}
            showSearch
            value={activeFeature}
            onChange={(value) =>
              setCleaningDraft((current) => ({ ...current, feature: value }))
            }
            options={distributionBins}
            optionFilterProp="label"
            disabled={distributionBins.length === 0}
          />
        </div>
        <DistributionCompare
          feature={activeFeature}
          before={before}
          after={after}
          afterReason={after?.reason}
        />
      </SectionCard>

      <SectionCard
        title={
          <LabelWithTip label="按年正例率" title="这张图在回答什么">
            <LabelRateTip />
          </LabelWithTip>
        }
      >
        {labelStats ? (
          <LabelRateChart buckets={labelStats.buckets} />
        ) : (
          <p className="muted">暂无按年的标签统计。</p>
        )}
      </SectionCard>

      <WorkflowNext
        step="02 · 数据准备"
        title="样本确认后进入模型训练"

        actions={
          <>
            <Button
              type="primary"
              disabled={repositoryId === null || !stats || stats.total === 0}
              onClick={() => goTo({ view: "training" })}
            >
              进入模型训练
            </Button>
            <Button className="soft-button" onClick={() => goTo({ view: "repositories" })}>
              返回仓库管理
            </Button>
          </>
        }
      />
      <Modal
        open={semanticRow !== null}
        title={`代码语义向量 · ${semanticRow?.commit_hash.slice(0, 10) ?? ""}`}
        footer={null}
        width={720}
        onCancel={() => setSemanticRow(null)}
      >
        {semanticRow?.semantic_vector && semanticRow.semantic_vector.length > 0 ? (
          <div className="semantic-vector-grid" aria-label="代码语义向量">
            {semanticRow.semantic_vector.map((value, index) => (
              <span key={`s${index}`} className="semantic-vector-item">
                <code>s{index}</code>
                <strong>{value.toFixed(4)}</strong>
              </span>
            ))}
          </div>
        ) : (
          <p className="muted">该样本没有语义向量。</p>
        )}
      </Modal>
        </>
      )}
    </PageFrame>
  );
}
