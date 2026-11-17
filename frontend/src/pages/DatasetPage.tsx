import {
  Alert,
  App as AntApp,
  Button,
  Checkbox,
  Empty,
  Select,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  fetchFeatureDistribution,
  fetchLabelStats,
  fetchSampleStats,
  fetchSamples,
  fetchSzzTrace,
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
  SzzTrace,
} from "../api/samples";
import { DistributionCompare } from "../components/charts/DistributionCompare";
import { LabelRateChart } from "../components/charts/LabelRateChart";
import { CsvUploadCard } from "../components/CsvUploadCard";
import { DatasetImportCard } from "../components/DatasetImportCard";
import { DatasetRegistryCard } from "../components/DatasetRegistryCard";
import { FilterBar } from "../components/console/FilterBar";
import { PageFrame } from "../components/console/PageFrame";
import { StatTile } from "../components/console/StatTile";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import { StateHint } from "../components/StateHint";
import { TablePagination } from "../components/TablePagination";
import { FEATURE_META, formatFeatureValue } from "../utils/features";
import { formatAuthor, formatDateTime } from "../utils/format";
import { sanitizeFilename, saveBlob } from "../utils/download";
import { usePersistedSetting } from "../hooks/usePersistedSetting";

/** 每页条数，与后端分页约定一致。 */
const PAGE_SIZE = 20;

/** 页面上可选的清洗步骤；顺序即展示顺序。 */
const CLEANING_STEPS: { value: CleaningStep; label: string; hint: string }[] = [
  { value: "dedupe", label: "去除重复样本", hint: "Kamei 14 维特征完全相同的提交视为重复" },
  { value: "drop_missing", label: "处理缺失特征", hint: "特征取不到的样本不再以 0 顶替，单独处理" },
  {
    value: "resolve_inconsistent",
    label: "处理不一致标注",
    hint: "同一提交被 SZZ 与上传数据集给出相反标注时，排除该样本",
  },
  {
    value: "normalize",
    label: "归一化处理",
    hint: "按当前样本拟合 min-max 区间，记录每一维归一化前后的均值与标准差",
  },
];

const FEATURE_SET_OPTIONS: { value: FeatureSet; label: string }[] = [
  { value: "kamei14", label: "仅 Kamei 14 维" },
  { value: "kamei14+semantic", label: "14 维 + 代码语义" },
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

/** 展开行里的 14 维特征表。 */
function FeatureDetail({ features }: { features: SampleItem["features"] }) {
  return (
    <div className="feature-detail">
      <table className="feature-detail-table">
        <thead>
          <tr>
            <th>特征</th>
            <th>名称</th>
            <th>取值</th>
          </tr>
        </thead>
        <tbody>
          {FEATURE_META.map((meta) => (
            <tr key={meta.key}>
              <td>{meta.short}</td>
              <td>{meta.name}</td>
              <td>{formatFeatureValue(features[meta.key], meta.kind)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** 标注溯源区块：按需加载，避免一次拉满整页。 */
function SzzPanel({ trace, loading }: { trace: SzzTrace | undefined; loading: boolean }) {
  if (loading) return <p className="muted">正在读取标注溯源…</p>;
  if (!trace) return null;

  if (!trace.labeled || trace.fix_commits.length === 0) {
    return (
      <p className="muted">
        无溯源链路：该提交{!trace.labeled ? "尚未标注" : "未被判定为引入缺陷"}，没有可用于回溯的修复提交。
      </p>
    );
  }

  return (
    <div className="szz-panel">
      <p className="szz-head">
        缺陷类型：<strong>{trace.defect_type ?? "未分类"}</strong>
        <span className="muted">（由 {trace.fix_commits.length} 个修复提交回溯得到）</span>
      </p>
      <ol className="szz-chain">
        {trace.fix_commits.map((commit) => (
          <li className="szz-node" key={commit.commit_hash}>
            <span className="szz-node-kicker">修复提交</span>
            <code className="mono">{commit.commit_hash.slice(0, 10)}</code>
            <span className="muted">
              {formatAuthor(commit.author)} · {formatDateTime(commit.committed_at)} · 改动{" "}
              {commit.changed_lines} 行
            </span>
          </li>
        ))}
      </ol>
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
  const featureSet = consoleState.featureSet;
  const { items: repositories } = useRepositories();
  const [labeledOnly, setLabeledOnly] = useState(false);
  const [datasetRefresh, setDatasetRefresh] = useState(0);
  const [datasetMode, setDatasetMode] = usePersistedSetting<"repo" | "public">(
    "dataset.mode",
    "repo",
  );

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(PAGE_SIZE);
  const [samples, setSamples] = useState<SamplePage | null>(null);
  const [stats, setStats] = useState<SampleStats | null>(null);
  const [labelStats, setLabelStats] = useState<LabelStats | null>(null);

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

  const [traces, setTraces] = useState<Record<string, SzzTrace | null>>({});
  const [traceLoading, setTraceLoading] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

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
            labeledOnly,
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
    [repositoryId, featureSet, labeledOnly, pageSize],
  );

  // 未选仓库前不发起样本查询（规格：选定后才查询）
  useEffect(() => {
    if (repositoryId === null) return;
    void loadSamples(page);
  }, [repositoryId, page, loadSamples]);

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
    async (repositoryIdValue: number, featureKey: string) => {
      try {
        const [beforeData, afterData] = await Promise.all([
          fetchFeatureDistribution(repositoryIdValue, featureKey, "before"),
          fetchFeatureDistribution(repositoryIdValue, featureKey, "after").catch(() => null),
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

  useEffect(() => {
    if (repositoryId === null) {
      setBefore(null);
      setAfter(null);
      return;
    }
    void loadDistribution(repositoryId, feature);
  }, [repositoryId, feature, loadDistribution]);

  /** 切换仓库 / 特征集时把分页与清洗结果复位，避免带着上一个仓库的痕迹。 */
  const handleRepositoryChange = (value: number) => {
    setConsoleState({ repo: value });
    setCleaning(null);
    setTraces({});
  };

  const handleFeatureSetChange = (value: FeatureSet) => {
    setConsoleState({ featureSet: value });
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
      const result = await runCleaning(repositoryId, steps);
      setCleaning(result);
      await loadSamples(page);
      await loadDistribution(repositoryId, feature);
    } catch (cause) {
      setCleaningError(asApiError(cause).message);
    } finally {
      setCleaningPending(false);
    }
  };

  const handleTrace = async (commitHash: string) => {
    if (repositoryId === null) return;
    setTraceLoading(commitHash);
    try {
      const trace = await fetchSzzTrace(commitHash, repositoryId);
      setTraces((current) => ({ ...current, [commitHash]: trace }));
    } catch (cause) {
      setTraces((current) => ({ ...current, [commitHash]: null }));
      setError(asApiError(cause).message);
    } finally {
      setTraceLoading(null);
    }
  };

  const handleExport = async (format: "csv" | "xlsx" = "csv") => {
    if (repositoryId === null || exporting) return;
    setExporting(true);
    try {
      const result = await exportSamples(repositoryId, featureSet, format);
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

  const columns = useMemo<ColumnsType<SampleItem>>(
    () => [
      {
        title: "提交",
        dataIndex: "commit_hash",
        render: (hash: string) => <code className="mono">{hash.slice(0, 10)}</code>,
      },
      {
        title: "作者",
        dataIndex: "author",
        render: (author: string | null) => formatAuthor(author),
      },
      {
        title: "提交时间",
        dataIndex: "committed_at",
        align: "center",
        render: (value: string) => formatDateTime(value),
      },
      {
        title: "缺陷标签",
        dataIndex: "label",
        width: 110,
        align: "center",
        render: (label: boolean | null) => <LabelTag label={label} />,
      },
    ],
    // handleTrace 依赖 repositoryId，随之下面的依赖足够
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [repositoryId],
  );

  const distributionBins = FEATURE_META.map((meta) => ({
    value: meta.key,
    label: `${meta.short} · ${meta.name}`,
  }));

  return (
    <PageFrame
        eyebrow="数据接入"
        title="数据集"
        description={
          datasetMode === "repo"
            ? "自己收集：接入 Git 仓库，用 SZZ 回溯缺陷并计算 Kamei 14 维特征。"
            : "公开数据集：导入 Kamei JIT / JIT-Defects4J 或上传 CSV/Excel，做质量分析与基准训练。"
        }
        actions={
          datasetMode === "repo" ? (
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
            <Button
              className="soft-button"
              loading={exporting}
              disabled={repositoryId === null}
              onClick={() => void handleExport("xlsx")}
            >
              导出样本 Excel
            </Button>
          </>
          ) : null
        }
      >

      <SectionCard className="dataset-mode-card">
        <div className="dataset-mode-switch">
          <div className="data-source-paths dataset-mode-paths">
            <button
              type="button"
              aria-pressed={datasetMode === "repo"}
              className={`data-source-path${datasetMode === "repo" ? " is-active" : ""}`}
              onClick={() => setDatasetMode("repo")}
            >
              <span className="panel-kicker">方案一</span>
              <h3>自己收集</h3>
              <p>接入 Git 仓库，用 SZZ 回溯引入提交，计算 Kamei 14 维特征。</p>
              <span className="data-source-path-note">
                查看仓库样本、清洗并对比前后分布；训练时使用本仓库的 SZZ 标签。
              </span>
            </button>
            <button
              type="button"
              aria-pressed={datasetMode === "public"}
              className={`data-source-path is-public${
                datasetMode === "public" ? " is-active" : ""
              }`}
              onClick={() => setDatasetMode("public")}
            >
              <span className="panel-kicker">方案二</span>
              <h3>使用公开数据集</h3>
              <p>导入 Kamei JIT / JIT-Defects4J，查看样本与质量，并做基准训练。</p>
              <span className="data-source-path-note">
                导入或上传公开数据，查看样本与质量；可直接做基准训练，不依赖仓库。
              </span>
            </button>
          </div>
        </div>
      </SectionCard>

      {datasetMode === "repo" && (
        <SectionCard>
          <FilterBar className="dataset-filter">
            <div className="filter-block">
              <span className="filter-label">仓库</span>
              <Select
                aria-label="仓库"
                style={{ minWidth: 280 }}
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
              <span className="filter-label">特征集</span>
              <Select
                aria-label="特征集"
                style={{ minWidth: 180 }}
                value={featureSet}
                onChange={handleFeatureSetChange}
                options={FEATURE_SET_OPTIONS}
              />
            </div>
            <div className="filter-block filter-check">
              <Checkbox
                checked={labeledOnly}
                onChange={(event) => {
                  setLabeledOnly(event.target.checked);
                  setPage(1);
                }}
              >
                只看已标注
              </Checkbox>
            </div>
          </FilterBar>
        </SectionCard>
      )}

      {datasetMode === "public" && (
        <>
          <div className="dataset-import-grid">
            <DatasetImportCard onImported={() => setDatasetRefresh((value) => value + 1)} />
            <CsvUploadCard onUploaded={() => setDatasetRefresh((value) => value + 1)} />
          </div>
          <DatasetRegistryCard repositoryId={repositoryId} refreshKey={datasetRefresh} />
        </>
      )}

      {datasetMode === "repo" && (
        <>
          {error && (
            <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />
          )}

      <div className="stat-row">
        <StatTile label="样本总数" value={stats ? String(stats.total) : "—"} hint="该仓库已构建样本" />
        <StatTile label="已标注" value={stats ? String(stats.labeled) : "—"} hint="含 SZZ 或导入标签" />
        <StatTile label="缺陷样本" value={stats ? String(stats.defects) : "—"} hint="label = 引入缺陷" />
        <StatTile
          label="正例率"
          value={stats ? formatRate(stats.positive_rate) : "—"}
          hint={stats && stats.labeled === 0 ? "尚无已标注样本" : "缺陷数 / 已标注数"}
        />
      </div>

      <SectionCard
        title="样本浏览"
        extra={<span className="panel-kicker">② 缺陷数据收集</span>}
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
              expandable={{
                expandedRowRender: (row) => {
                  const requested = Object.prototype.hasOwnProperty.call(
                    traces,
                    row.commit_hash,
                  );
                  return (
                    <>
                      <FeatureDetail features={row.features} />
                      {requested ? (
                        <SzzPanel
                          trace={traces[row.commit_hash] ?? undefined}
                          loading={traceLoading === row.commit_hash}
                        />
                      ) : (
                        <Button
                          size="small"
                          loading={traceLoading === row.commit_hash}
                          onClick={() => void handleTrace(row.commit_hash)}
                        >
                          查看标注溯源
                        </Button>
                      )}
                    </>
                  );
                },
              }}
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
        extra={<span className="panel-kicker">③ 数据清洗与预处理</span>}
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
              <span className="muted">{step.hint}</span>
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
            {cleaning.normalization && (
              <div className="cleaning-normalization" aria-label="归一化前后统计">
                <div className="cleaning-normalization-head">
                  <span>
                    归一化（min-max，按 {cleaning.normalization.samples} 条未排除样本拟合）
                  </span>
                  <span className="muted">
                    这是诊断口径，只说明这一步做了什么；训练时区间只用训练集拟合
                  </span>
                </div>
                <table className="cleaning-normalization-table">
                  <thead>
                    <tr>
                      <th scope="col">特征</th>
                      <th scope="col">区间</th>
                      <th scope="col">均值（前 → 后）</th>
                      <th scope="col">标准差（前 → 后）</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(cleaning.normalization.features).map(([name, item]) => (
                      <tr key={name}>
                        <td>{name}</td>
                        <td>
                          [{item.min.toFixed(2)}, {item.max.toFixed(2)}]
                        </td>
                        <td>
                          {item.mean_before.toFixed(3)} → {item.mean_after.toFixed(3)}
                        </td>
                        <td>
                          {item.std_before.toFixed(3)} → {item.std_after.toFixed(3)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}

        <div className="distribution-head">
          <span className="filter-label">选择特征查看清洗前后分布</span>
          <Select
            aria-label="分布特征"
            style={{ minWidth: 240 }}
            value={feature}
            onChange={(value) =>
              setCleaningDraft((current) => ({ ...current, feature: value }))
            }
            options={distributionBins}
          />
        </div>
        <DistributionCompare
          feature={feature}
          before={before}
          after={after}
          afterReason={after?.reason}
        />
      </SectionCard>

      <SectionCard
        title="按年正例率"
        extra={<span className="panel-kicker">标签分布</span>}
      >
        {labelStats ? (
          <LabelRateChart buckets={labelStats.buckets} />
        ) : (
          <p className="muted">暂无按年的标签统计。</p>
        )}
        <p className="muted">
          没有已标注样本的年份显示为空心断点，不按 0% 处理——否则曲线会出现不存在的谷底。
        </p>
      </SectionCard>

      <WorkflowNext
        step="02 · 数据准备"
        title="样本确认后进入模型训练"
        description="当前仓库与特征集会一并带入训练页；先确认已标注样本和清洗结果，再开始训练模型。"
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
        </>
      )}
    </PageFrame>
  );
}
