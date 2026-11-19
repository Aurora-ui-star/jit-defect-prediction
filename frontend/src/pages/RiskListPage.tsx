import { App as AntApp, Button, Select, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import { describeModelScope, fetchModels, findModelById, modelLabel } from "../api/models";
import type { ModelRun } from "../api/models";
import { exportRiskList, fetchRiskPredictions } from "../api/predictions";
import type {
  RiskPredictionItem,
  RiskPredictionPage,
  RiskSort,
} from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { FilterBar } from "../components/console/FilterBar";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
} from "../utils/repositoryLabel";
import { TablePagination } from "../components/TablePagination";
import { ProbabilityBar } from "../components/ProbabilityBar";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { StateHint } from "../components/StateHint";
import { sanitizeFilename, saveBlob } from "../utils/download";
import { usePersistedSetting } from "../hooks/usePersistedSetting";
import { useAutoRefresh } from "../hooks/useAutoRefresh";
import { formatAuthor, formatDateTime } from "../utils/format";
import { DEFECT_THRESHOLD, parseRiskLevel } from "../utils/risk";
import type { RiskLevel } from "../utils/risk";
import {
  DEFAULT_RISK_SORT,
  EMPTY_MESSAGES,
  RISK_LEVEL_OPTIONS,
  RISK_SORT_OPTIONS,
  emptyKindOf,
} from "../utils/riskList";

interface ListError {
  code: string;
  message: string;
}

interface RiskFilterDraft {
  level: RiskLevel | null;
  sort: RiskSort;
}

const DEFAULT_RISK_FILTERS: RiskFilterDraft = {
  level: null,
  sort: DEFAULT_RISK_SORT,
};

/**
 * 风险提交列表页（任务 8.2）。
 *
 * 与 Figma 一致，**仓库是左侧筛选栏的第一项**——本页自己持有仓库选择，
 * 不依赖外部先替用户选好。这样从「仓库管理」直接点导航也能进来，
 * 不会因为「还没选仓库」被退回上一页。
 *
 * 默认按缺陷概率降序展示，支持按风险等级筛选、按概率或时间排序、分页，
 * 并区分「尚无预测结果」「筛选为空」「分页越界」三种空状态。
 */
export function RiskListPage() {
  // 导出成功/失败用消息提示，避免在表格上方插一条持久横幅
  const { message } = AntApp.useApp();

  // 仓库与筛选条件都存在 URL 里：切页面、进详情再返回、刷新都不会丢
  const consoleState = useConsoleState();
  const { level, sort, page, size } = consoleState;
  const repositoryId = consoleState.repo;
  const {
    items: repositories,
    current: currentRepository,
    loaded: reposLoaded,
    error: reposError,
  } = useRepositories();

  const [data, setData] = useState<RiskPredictionPage | null>(null);
  const [error, setError] = useState<ListError | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [savedFilters, setSavedFilters, savedFiltersReady] =
    usePersistedSetting<RiskFilterDraft>("risk.filters", DEFAULT_RISK_FILTERS);
  const filtersRestoredRef = useRef(false);

  // 训练、预测或清洗完成后其它页面会广播变更；回到本页/重新聚焦时也自动重拉，
  // 免得用户还要手动点「刷新」。
  useAutoRefresh(() => {
    setReloadKey((value) => value + 1);
  });

  // 只在 URL 没有显式筛选参数时恢复上次选择；分享链接永远优先。
  useEffect(() => {
    if (!savedFiltersReady || filtersRestoredRef.current) return;
    filtersRestoredRef.current = true;
    const params = new URLSearchParams(window.location.search);
    if (params.has("level") || params.has("sort")) return;
    if (
      savedFilters.level !== DEFAULT_RISK_FILTERS.level ||
      savedFilters.sort !== DEFAULT_RISK_FILTERS.sort
    ) {
      setConsoleState(
        { level: savedFilters.level, sort: savedFilters.sort },
        "replace",
      );
    }
  }, [savedFilters, savedFiltersReady]);

  /**
   * 全库模型清单，用于把 `model_run_id` 翻成模型名。
   *
   * 只取一次：同一批预测共用同一个审查模型，翻页不需要重查。
   * 取不到时不影响列表本身——顶部退回显示 `#id`，不因为一个展示项拖垮整页。
   */
  const [models, setModels] = useState<ModelRun[]>([]);

  // 模型清单与仓库列表并行取；失败就保持空数组，顶部退回显示 #id
  useEffect(() => {
    let cancelled = false;
    fetchModels()
      .then((data) => {
        if (!cancelled) setModels(data.items);
      })
      .catch(() => {
        if (!cancelled) setModels([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    // 还没有可用仓库时不要发预测请求，否则会打到一个不存在的 id 上
    if (repositoryId === null) {
      setLoading(false);
      return;
    }
    // 仓库列表尚未就绪：先不发请求，等它回来再判断这个 id 是否真实存在。
    // 否则会拿一个可能已被移除的 id 去打接口，白跑一次并闪一下错误。
    if (!reposLoaded) {
      setLoading(true);
      return;
    }
    // 列表已就绪但找不到该仓库（链接过期、仓库被移除）：不发请求，交给空态提示
    if (currentRepository === null) {
      setLoading(false);
      setData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchRiskPredictions(repositoryId, {
      sort,
      risk_level: level ?? undefined,
      page,
      size,
    })
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const apiError = asApiError(cause);
        setData(null);
        setError({ code: String(apiError.code), message: apiError.message });
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [repositoryId, sort, level, page, size, reloadKey, reposLoaded, currentRepository]);

  // 改筛选、排序或换仓库都写进 URL；页码回到 1 由状态层的 mergeConsoleState 统一处理，
  // 不再由每个页面各写一遍（之前漏写就会出现「筛了高风险却停在第 8 页」的空列表）
  const changeLevel = (next: RiskLevel | null) => {
    setConsoleState({ level: next });
    setSavedFilters((current) => ({ ...current, level: next }));
  };
  const changeSort = (next: RiskSort) => {
    setConsoleState({ sort: next });
    setSavedFilters((current) => ({ ...current, sort: next }));
  };
  const changeRepository = (next: number) => {
    setConsoleState({ repo: next });
  };

  /**
   * 进详情：只写 URL。
   *
   * 改造前靠 `onSelectCommit` 回调层层传到 App，再由 App 拼 URL；现在页面自己就知道
   * 该去哪，返回时 URL 里的 level / sort / page 还在，能原样回到刚才那一页。
   */
  const openDetail = (commitHash: string) => {
    goTo({ view: "detail", commit: commitHash });
  };

  /**
   * 导出当前筛选条件下的风险清单。
   *
   * 只带 sort 与 risk_level，不带分页——导出的是「整个筛选结果」而非当前页，
   * 这一点与后端的导出契约一致。
   */
  const handleExport = async (format: "csv" | "xlsx" = "csv") => {
    if (repositoryId === null || exporting) return;
    setExporting(true);
    try {
      const result = await exportRiskList(
        repositoryId,
        { sort, risk_level: level ?? undefined },
        format,
      );
      saveBlob(result.blob, sanitizeFilename(result.filename));
      message.success(
        result.rowCount === null
          ? "已开始下载"
          : `已导出 ${result.rowCount} 条风险提交`,
      );
    } catch (cause: unknown) {
      const apiError = asApiError(cause);
      // 「未就绪」要给可操作的提示，不能只说"导出失败"
      message.error(
        apiError.code === ERROR_CODES.PREDICTION_NOT_READY
          ? "该仓库尚无预测结果，暂无可导出的风险清单"
          : `导出失败：${apiError.message}`,
      );
    } finally {
      setExporting(false);
    }
  };

  // 把列表返回的 model_run_id 翻成具体模型；查不到时为 null，顶部退回 #id
  const activeModel = findModelById(models, data?.model_run_id ?? null);
  const modelScope = data
    ? describeModelScope(
        data.model_scope,
        data.model_source_repository_id == null
          ? null
          : formatRepositoryLabelById(
              data.model_source_repository_id,
              repositories,
            ),
      )
    : null;

  const notReady = error?.code === ERROR_CODES.PREDICTION_NOT_READY;
  const emptyKind = data
    ? emptyKindOf({ total: data.total, itemCount: data.items.length, filterLevel: level })
    : "none";
  const pageItems = data?.items ?? [];
  const highOnPage = pageItems.filter((item) => item.risk_level === "HIGH").length;
  // 阈值以仓库配置为准，未配置时沿用全局 0.5；文案跟着它走，避免和后端判定对不上
  const defectThreshold = currentRepository?.threshold ?? DEFECT_THRESHOLD;
  const averageProbability =
    pageItems.length === 0
      ? null
      : pageItems.reduce((sum, item) => sum + item.risk_probability, 0) / pageItems.length;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / size)) : null;
  const priorityItems = [...pageItems]
    .sort((left, right) => right.risk_probability - left.risk_probability)
    .slice(0, 3);
  // 本页概率分布比“有/无缺陷”更有信息量：能看出本页是集中在高概率，
  // 还是大量临界样本；按 20% 一档分桶，最高档排在最上面。
  const probabilityBuckets = [
    { label: "80–100%", min: 0.8, max: 1.0001 },
    { label: "60–80%", min: 0.6, max: 0.8 },
    { label: "40–60%", min: 0.4, max: 0.6 },
    { label: "20–40%", min: 0.2, max: 0.4 },
    { label: "0–20%", min: 0, max: 0.2 },
  ].map((bucket) => ({
    ...bucket,
    count: pageItems.filter(
      (item) =>
        item.risk_probability >= bucket.min && item.risk_probability < bucket.max,
    ).length,
  }));
  const maxBucketCount = Math.max(1, ...probabilityBuckets.map((bucket) => bucket.count));
  const formatMetric = (value: number | null | undefined) =>
    value === null || value === undefined ? "—" : value.toFixed(3);

  const columns: ColumnsType<RiskPredictionItem> = [
    {
      title: "提交",
      key: "commit",
      width: 200,
      render: (_, record) => (
        <span className="risk-commit-cell">
          <code className="commit-hash">{record.commit_hash.slice(0, 7)}</code>
          <span className="risk-commit-meta">
            <span>{formatAuthor(record.author)}</span>
            <span aria-hidden="true">·</span>
            <span>{formatDateTime(record.committed_at)}</span>
          </span>
        </span>
      ),
    },
    {
      title: "缺陷概率",
      dataIndex: "risk_probability",
      width: 160,
      align: "center",
      render: (value: number, record) => (
        <ProbabilityBar value={value} level={record.risk_level} />
      ),
    },
    {
      title: "风险等级",
      dataIndex: "risk_level",
      width: 90,
      align: "center",
      render: (level_: RiskLevel) => <RiskLevelTag level={level_} />,
    },
    {
      title: "模型",
      key: "model",
      width: 120,
      render: () =>
        activeModel ? (
          <span className="risk-model-cell">
            <strong>{modelLabel(activeModel.model_type)}</strong>
            <span className="muted">#{activeModel.id} · {modelScope}</span>
          </span>
        ) : data ? (
          <span className="muted">版本 #{data.model_run_id}</span>
        ) : (
          "—"
        ),
    },
    {
      title: "操作",
      key: "actions",
      width: 90,
      align: "center",
      fixed: "right",
      render: (_, record) => (
        <Button
          type="link"
          size="small"
          onClick={(event) => {
            // 整行也可点击，这里阻止冒泡避免触发两次
            event.stopPropagation();
            openDetail(record.commit_hash);
          }}
        >
          查看详情
        </Button>
      ),
    },
  ];

  return (
    <PageFrame
      className="risk-page"
      eyebrow="审查队列"
      title="风险提交列表"
      description="从提交级风险、模型审查效率与可疑代码行三个层面组织审查优先级。"
      actions={
        data ? (
          <span className="model-badge">
            <span className="model-badge-dot" aria-hidden="true" />
            {activeModel ? (
              <>
                {modelScope} ·{" "}
                {modelLabel(activeModel.model_type)}
                <span className="model-badge-meta">
                  #{activeModel.id} · {activeModel.feature_set}
                </span>
              </>
            ) : (
              <>
                {modelScope} ·
                当前审查版本 #{data.model_run_id}
              </>
            )}
          </span>
        ) : undefined
      }
    >
      {repositoryId !== null && (
        <section className="risk-overview-grid" aria-label="风险概览">
          <article className="risk-overview-card">
            <span className="risk-overview-label">匹配提交</span>
            <strong>{data ? data.total : "—"}</strong>
            <span className="risk-overview-hint">
              {data ? `当前第 ${page} / ${totalPages} 页` : "等待预测数据"}
            </span>
          </article>
          <article
            className={`risk-overview-card${data && highOnPage > 0 ? " is-high" : ""}`}
          >
            <span className="risk-overview-label">当前页有缺陷</span>
            <strong>{data ? highOnPage : "—"}</strong>
            <span className="risk-overview-hint">
              {pageItems.length > 0
                ? `占本页 ${((highOnPage / pageItems.length) * 100).toFixed(0)}%`
                : "本页暂无提交"}
            </span>
          </article>
          <article className="risk-overview-card">
            <span className="risk-overview-label">当前页平均概率</span>
            <strong>
              {averageProbability === null ? "—" : `${(averageProbability * 100).toFixed(1)}%`}
            </strong>
            <span className="risk-overview-hint">
              {pageItems.length > 0 ? `基于本页 ${pageItems.length} 条提交` : "尚未加载提交"}
            </span>
          </article>
          <article className="risk-overview-card is-model">
            <span className="risk-overview-label">Effort-aware 审查效率</span>
            <strong>{formatMetric(activeModel?.recall_at_20pct_loc)}</strong>
            <span className="risk-overview-hint">
              Recall@20%LOC · Popt {formatMetric(activeModel?.popt)}
            </span>
          </article>
        </section>
      )}

      <SectionCard
        className="risk-filter-panel"
        title="筛选与排序"
        description="筛选条件与分页会同步到地址栏，刷新或返回时保持当前审查上下文。"
        extra={<span className="panel-kicker">LIVE</span>}
      >
        <FilterBar label="风险提交筛选" className="risk-filter-grid">
          <div className="filter-block">
            <span className="filter-label">仓库</span>
            <Select
              value={repositoryId ?? undefined}
              placeholder="选择仓库"
              style={{ width: "100%" }}
              onChange={changeRepository}
              options={repositories.map((repo) => ({
                value: repo.id,
                label: formatRepositoryLabel(repo),
              }))}
            />
          </div>

          <div className="filter-block">
            <span className="filter-label">排序</span>
            <Select
              value={sort}
              onChange={(value) => changeSort(value)}
              style={{ width: "100%" }}
              options={RISK_SORT_OPTIONS.map((option) => ({
                value: option.value,
                label: option.label,
              }))}
            />
          </div>

          <div className="filter-block">
            <span className="filter-label">缺陷结论</span>
            <Select
              value={level ?? ""}
              onChange={(value) => changeLevel(parseRiskLevel(value))}
              style={{ width: "100%" }}
              options={RISK_LEVEL_OPTIONS.map((option) => ({
                value: option.value ?? "",
                label: option.label,
              }))}
            />
          </div>

          <Button
            className="soft-button risk-reset-button"
            onClick={() => {
              changeLevel(null);
              changeSort(DEFAULT_RISK_SORT);
              setSavedFilters(DEFAULT_RISK_FILTERS);
            }}
          >
            重置
          </Button>

          <p className="form-hint risk-filter-hint">
            判定口径：缺陷概率 ≥ {(defectThreshold * 100).toFixed(0)}% 判为「有缺陷」，低于该值判为「无缺陷」。
          </p>
        </FilterBar>
      </SectionCard>

      <SectionCard
        className="risk-result-panel"
        title="提交列表"
        extra={
          <div className="card-extra-row">
            {data && <span className="panel-kicker">共 {data.total} 条</span>}
            <Button
              type="text"
              size="small"
              className="inline-action"
              disabled={loading || exporting || repositoryId === null || (data?.total ?? 0) === 0}
              title={(data?.total ?? 0) === 0 ? "当前筛选条件下没有可导出的提交" : undefined}
              onClick={() => {
                void handleExport("csv");
              }}
            >
              {exporting ? "导出中…" : "导出 CSV"}
            </Button>
            <Button
              type="text"
              size="small"
              className="inline-action"
              disabled={loading || exporting || repositoryId === null || (data?.total ?? 0) === 0}
              title={(data?.total ?? 0) === 0 ? "当前筛选条件下没有可导出的提交" : undefined}
              onClick={() => {
                void handleExport("xlsx");
              }}
            >
              导出 Excel
            </Button>
            <Button
              type="text"
              size="small"
              className="inline-action"
              disabled={loading || repositoryId === null}
              onClick={() => setReloadKey((value) => value + 1)}
            >
              刷新
            </Button>
          </div>
        }
      >
        {reposLoaded && currentRepository === null && (
          <StateHint
            kind="empty"
            message={
              reposError
                ? `仓库列表加载失败：${reposError}`
                : repositories.length === 0
                  ? "还没有可分析的仓库。请先在「仓库管理」接入仓库并完成解析，再回来查看风险提交。"
                  : "地址栏指定的仓库不存在，可能已被移除。请在筛选区重新选择仓库。"
            }
            action={
              !reposError && repositories.length === 0 ? (
                <Button type="primary" onClick={() => goTo({ view: "repositories" })}>
                  去接入仓库
                </Button>
              ) : undefined
            }
          />
        )}

        {repositoryId !== null && loading && (
          <StateHint kind="loading" message="正在加载风险提交…" />
        )}

        {repositoryId !== null && !loading && error && (
          <StateHint
            kind="error"
            message={
              notReady
                ? `${error.message}（${error.code}）该仓库的离线分析尚未完成，完成后即可查看风险提交。`
                : `加载失败：${error.message}`
            }
            action={
              notReady ? (
                <Button type="primary" onClick={() => goTo({ view: "repositories" })}>
                  查看仓库进度
                </Button>
              ) : (
                <Button type="primary" onClick={() => setReloadKey((value) => value + 1)}>
                  重试
                </Button>
              )
            }
          />
        )}

        {repositoryId !== null && !loading && !error && data && emptyKind !== "none" && (
          <StateHint
            kind="empty"
            message={EMPTY_MESSAGES[emptyKind]}
            action={
              emptyKind === "page-out-of-range" ? (
                <Button type="primary" onClick={() => setConsoleState({ page: 1 })}>
                  返回第一页
                </Button>
              ) : undefined
            }
          />
        )}

        {repositoryId !== null && !loading && !error && data && emptyKind === "none" && (
          <>
            <Table<RiskPredictionItem>
              rowKey="commit_hash"
              className="risk-table"
              dataSource={data.items}
              columns={columns}
              pagination={false}
              size="middle"
              tableLayout="fixed"
              scroll={{ x: 660 }}
              onRow={(record) => ({
                className: "row-clickable",
                onClick: () => openDetail(record.commit_hash),
              })}
            />
            <TablePagination
              page={page}
              size={size}
              total={data.total}
              onChangePage={(next) => setConsoleState({ page: next })}
              onChangeSize={(next) => setConsoleState({ size: next })}
            />
          </>
        )}
      </SectionCard>

      {data && emptyKind === "none" && (
        <div className="risk-insight-grid">
          <SectionCard
            className="risk-insight-card"
            title="本页概率分布"
            description="按缺陷概率分桶；越靠上越应优先审查。"
            extra={<span className="panel-kicker">PROBABILITY</span>}
          >
            <div className="risk-probability-chart">
              {probabilityBuckets.map((bucket) => (
                <div className="risk-probability-row" key={bucket.label}>
                  <span className="risk-probability-label">{bucket.label}</span>
                  <span className="risk-probability-track">
                    <span
                      style={{ width: `${(bucket.count / maxBucketCount) * 100}%` }}
                    />
                  </span>
                  <strong>{bucket.count}</strong>
                </div>
              ))}
            </div>
          </SectionCard>

          <SectionCard
            className="risk-insight-card"
            title="优先审查建议"
            description="按当前页缺陷概率从高到低排列，可直接进入详情定位可疑代码行。"
            extra={<span className="panel-kicker">REVIEW NEXT</span>}
          >
            {priorityItems.length > 0 ? (
              <>
                <ol className="risk-review-list">
                  {priorityItems.map((item, index) => (
                    <li key={item.commit_hash}>
                      <button
                        type="button"
                        className="risk-review-item"
                        onClick={() => openDetail(item.commit_hash)}
                      >
                        <span className="risk-review-rank">{index + 1}</span>
                        <span className="risk-review-copy">
                          <strong>{item.commit_hash.slice(0, 7)}…</strong>
                          <span>
                            {formatAuthor(item.author)} · {formatDateTime(item.committed_at)}
                          </span>
                        </span>
                        <RiskLevelTag level={item.risk_level} />
                      </button>
                    </li>
                  ))}
                </ol>
                <p className="risk-effort-note">
                  先处理高概率提交，再结合详情中的 14 维证据、SZZ 溯源和可疑代码行安排审查。
                </p>
              </>
            ) : (
              <p className="muted">当前页没有可审查的提交。</p>
            )}
          </SectionCard>
        </div>
      )}

      {data && emptyKind === "none" && (
        <WorkflowNext
          step="07 · 风险审查"
          title="审查完成后，回到趋势确认整体质量"
          description="单条提交的风险不等同于整体质量；趋势页会按时间和模块汇总缺陷引入率，帮助下一次迭代调整审查重点。"
          actions={
            <>
              <Button type="primary" onClick={() => goTo({ view: "dashboard" })}>
                查看质量趋势
              </Button>
              <Button className="soft-button" onClick={() => goTo({ view: "models" })}>
                调整默认模型
              </Button>
            </>
          }
        />
      )}
    </PageFrame>
  );
}
