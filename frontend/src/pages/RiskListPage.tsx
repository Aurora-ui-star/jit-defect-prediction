import { App as AntApp, Button, Select, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import { describeModelScope, fetchModels, findModelById, modelLabel } from "../api/models";
import type { ModelRun } from "../api/models";
import { exportRiskList, fetchRiskPredictions } from "../api/predictions";
import { updateThreshold } from "../api/repositories";
import type {
  RiskPredictionItem,
  RiskPredictionPage,
  RiskSort,
} from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { FilterBar } from "../components/console/FilterBar";
import { SectionCard } from "../components/console/SectionCard";
import { ThresholdPanel } from "../components/ThresholdPanel";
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
import { HelpTip, LabelWithTip } from "../components/HelpTip";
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
    reload: reloadRepositories,
  } = useRepositories();

  const [data, setData] = useState<RiskPredictionPage | null>(null);
  const [error, setError] = useState<ListError | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  /**
   * 阈值的草稿值与保存反馈。
   *
   * 输入框和滑块改的是草稿，点保存才写库：阈值一改，后端要重算这个仓库
   * 全部存量预测的风险等级，边拖边写会打出一串请求。
   */
  const [thresholdDraft, setThresholdDraft] = useState<number | null>(null);
  const [thresholdSaving, setThresholdSaving] = useState(false);
  const [thresholdError, setThresholdError] = useState<string | null>(null);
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
  const handleExport = async () => {
    if (repositoryId === null || exporting) return;
    setExporting(true);
    try {
      const result = await exportRiskList(repositoryId, {
        sort,
        risk_level: level ?? undefined,
      });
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
  const totalPages = data ? Math.max(1, Math.ceil(data.total / size)) : null;
  const priorityItems = [...pageItems]
    .sort((left, right) => right.risk_probability - left.risk_probability)
    .slice(0, 5);
  /**
   * 全库的缺陷提交数来自仓库行（`high_risk_commits`），不是当前页。
   *
   * 之前这里显示的是「当前页有缺陷 N 条」，翻页就变——用户看到 3 条会以为
   * 整个仓库只有 3 条要审。改成展示全量之后，这个数字才是「还剩多少活」。
   */
  const repoDefects = currentRepository?.high_risk_commits ?? null;
  const repoCommits = currentRepository?.commits ?? null;
  const defectShare =
    repoDefects === null || repoCommits === null || repoCommits === 0
      ? null
      : repoDefects / repoCommits;
  /** 本页最可疑的一条：卡片里直接给出哈希，点进去就是详情。 */
  const topItem = priorityItems[0] ?? null;

  /**
   * 当前生效的缺陷阈值。
   *
   * 列表里每条提交都带着「缺陷概率」和「风险等级」，但等级不是概率自己长出来的——
   * 是拿概率跟一个阈值比出来的。不把阈值写出来，用户看到某条 0.62 被判「无缺陷」
   * 会直接怀疑模型算错了。来源有两个：仓库单独配置的覆盖值，或全局默认 0.5。
   */
  const repoThreshold = currentRepository?.threshold ?? null;
  const threshold = repoThreshold ?? DEFECT_THRESHOLD;
  const thresholdFromRepo = repoThreshold !== null;
  /**
   * 输入框显示的值：用户还没动过就用仓库当前值。
   *
   * 仓库切换后草稿要作废，否则看到的是上一个仓库的阈值——
   * 保存下去就把两个仓库的设置搞混了。
   */
  const thresholdValue = thresholdDraft ?? threshold;
  useEffect(() => {
    setThresholdDraft(null);
    setThresholdError(null);
  }, [repositoryId]);

  /**
   * 保存阈值。
   *
   * 与评估页调同一个接口：阈值是仓库级设置，两页改的是同一个值。
   * 保存后必须重拉列表——风险等级是后端按新阈值重算的，不重拉页面还显示旧结论。
   */
  const handleSaveThreshold = async () => {
    if (!(thresholdValue > 0 && thresholdValue < 1)) {
      setThresholdError("阈值需满足 0 < 阈值 < 1");
      return;
    }
    if (repositoryId === null) {
      setThresholdError("先选择一个仓库，阈值是按仓库设置的");
      return;
    }
    setThresholdSaving(true);
    setThresholdError(null);
    try {
      const result = await updateThreshold(repositoryId, { threshold: thresholdValue });
      // 成功用轻提示：横条会一直占着版面，而这条信息看一眼就够
      message.success(
        `已保存阈值 ${thresholdValue.toFixed(2)}，本仓库 ${result.regraded} 条预测已按新阈值重算`,
      );
      // 草稿清零，让显示回到后端返回的真实值
      setThresholdDraft(null);
      // 列表里的风险等级与仓库行上的有缺陷数都变了，两处都要刷新
      setReloadKey((value) => value + 1);
      await reloadRepositories();
    } catch (cause) {
      setThresholdError(asApiError(cause).message);
    } finally {
      setThresholdSaving(false);
    }
  };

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
      title: (
        <span className="feature-col-head">
          缺陷概率
          <HelpTip title="概率与等级的关系">
            <p>模型给出的这条提交引入缺陷的可能性，0 到 1 之间的原始分数。</p>
            <p>
              右侧的风险等级由这个概率和<strong>缺陷阈值 {threshold.toFixed(2)}</strong>
              比较得出：达到阈值判为高风险，也就是有缺陷；低于阈值判为无缺陷。
            </p>
            <p>
              概率 0.62 却是低风险并不矛盾。阈值调到 0.7 时，它就会落到阈值以下。
              当前阈值显示在右上角。
            </p>
          </HelpTip>
        </span>
      ),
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

      actions={
        data ? (
          <div className="risk-head-badges">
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

            {/* 阈值是「概率 → 风险等级」的判定线，必须和模型信息放在一起看：
                换了模型或调了阈值，同一批提交的缺陷结论就会变。 */}
            <span className="risk-threshold-badge" aria-label="当前缺陷阈值">
              <span className="risk-threshold-caption">缺陷阈值</span>
              <strong className="risk-threshold-value">{threshold.toFixed(2)}</strong>
              <span className="risk-threshold-source">
                {thresholdFromRepo ? "本仓库" : "全局默认"}
              </span>
              <HelpTip title="这个阈值是干什么的">
                <p>
                  判定规则只有一条：<strong>缺陷概率达到 {threshold.toFixed(2)}</strong> 判为
                  <strong>有缺陷</strong>，低于这个值判为无缺陷。列表里的风险等级按这条线划分。
                </p>
                <p>
                  来源：
                  {thresholdFromRepo
                    ? "本仓库单独设置过阈值，优先于全局默认。"
                    : "该仓库没有单独设置，使用全局默认 0.5。"}
                </p>
                <p>
                  阈值调低，更多提交被判为有缺陷，漏报少但误报多，审查负担重；
                  阈值调高，只报最可疑的，误报少但可能漏掉真问题。
                </p>
                <p>
                  改动入口在模型评估与管理页。保存后本仓库的预测结论会按新阈值重算，
                  回到这里就能看到等级变化。
                </p>
              </HelpTip>
            </span>
          </div>
        ) : undefined
      }
    >
      {repositoryId !== null && (
        <section className="risk-overview-grid" aria-label="风险概览">
          <article className="risk-overview-card">
            <span className="risk-overview-label">
              待审查提交
              <HelpTip title="这个数字是什么">
                <p>当前筛选条件下需要看的提交条数。不按缺陷结论筛选时，就是全部已预测提交。</p>
                <p>它会随筛选变化。筛成有缺陷之后，只剩高风险的那部分。</p>
              </HelpTip>
            </span>
            <strong>{data ? data.total : "—"}</strong>
            <span className="risk-overview-hint">
              {data ? `第 ${page} / ${totalPages} 页` : "等待预测数据"}
            </span>
          </article>

          <article className="risk-overview-card is-high">
            <span className="risk-overview-label">
              有缺陷提交（全库）
              <HelpTip title="为什么不按当前页算">
                <p>整个仓库被判为有缺陷的提交总数，<strong>不随翻页变化</strong>。</p>
                <p>
                  按页统计容易误判工作量：第一页正好三条，看起来只剩三条要审，
                  翻到下一页又变成两条。想知道还剩多少活，得看全量。
                </p>
              </HelpTip>
            </span>
            <strong>{repoDefects === null ? "—" : repoDefects}</strong>
            <span className="risk-overview-hint">
              {repoCommits === null ? "仓库统计未加载" : `该仓库已解析 ${repoCommits} 条提交`}
            </span>
          </article>

          <article className="risk-overview-card">
            <span className="risk-overview-label">
              缺陷占比
              <HelpTip title="怎么算的">
                <p>计算方法：<strong>有缺陷提交 ÷ 该仓库已解析提交</strong>。</p>
                <p>
                  这个比例反映仓库本身有多少缺陷，跟模型准不准无关。
                  比例特别低（低于 10%）时值得留意：可能是标注还没覆盖全，代码质量未必真那么好。
                </p>
              </HelpTip>
            </span>
            <strong>
              {defectShare === null ? "—" : `${(defectShare * 100).toFixed(1)}%`}
            </strong>
            <span className="risk-overview-hint">
              缺陷提交占全部已解析提交的比例
            </span>
          </article>

          <article className="risk-overview-card is-model">
            <span className="risk-overview-label">
              本页最可疑
              <HelpTip title="这条怎么挑的">
                <p>当前页里缺陷概率最高的一条提交，先看它通常最划算。</p>
                <p>点数字可以直接进详情页，查看归因、可疑代码行与修复建议。</p>
              </HelpTip>
            </span>
            <button
              type="button"
              className="risk-overview-link"
              disabled={topItem === null}
              onClick={() => topItem && openDetail(topItem.commit_hash)}
            >
              {topItem === null
                ? "—"
                : `${(topItem.risk_probability * 100).toFixed(0)}%`}
            </button>
            <span className="risk-overview-hint">
              {topItem === null ? "本页暂无提交" : `提交 ${topItem.commit_hash.slice(0, 7)}`}
            </span>
          </article>
        </section>
      )}

      {/* 阈值卡片放在筛选之前：它决定整张表的「有缺陷 / 无缺陷」怎么分，
          先看到判定线再筛，比筛完再回头找不到原因要好。
          与评估页是同一个仓库级设置，改这里评估页的指标也会跟着重算。 */}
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
            <p>
              这是<strong>仓库级设置</strong>，与模型评估页共用同一个值：
              在这里改完，评估页的 F1、Precision、Recall、MCC 会按新阈值重算。
            </p>
          </LabelWithTip>
        }
      >
        {repositoryId === null ? (
          <p className="muted">先选择一个仓库，阈值是按仓库设置的。</p>
        ) : (
          <ThresholdPanel
            value={thresholdValue}
            onChange={setThresholdDraft}
            saving={thresholdSaving}
            onSave={() => void handleSaveThreshold()}
            error={thresholdError}
          />
        )}
      </SectionCard>

      <SectionCard
        className="risk-filter-panel"
        title="筛选与排序"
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
            <span className="filter-label">
              <LabelWithTip label="排序" title="两种排序口径怎么选">
                <p>缺陷概率降序：按模型输出的概率排，适合配合 AUC 等概率指标理解。</p>
                <p>
                  审查效率降序：按「缺陷概率 / √改动行数」排，优先看「每审一行能抓到多少缺陷」，
                  适合审查预算有限时使用；该口径看 Popt / Recall@20%LOC，不看 AUC。
                </p>
              </LabelWithTip>
            </span>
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
            <span className="filter-label">
              <LabelWithTip label="缺陷结论" title="有缺陷是怎么判出来的">
                <p>
                  按当前阈值 {threshold.toFixed(2)}（
                  {thresholdFromRepo ? "来源：本仓库设置" : "来源：全局默认"}）划分：
                  缺陷概率达到 {threshold.toFixed(2)} 记为有缺陷，其余记为无缺陷。
                </p>
                <p>筛选只影响列表显示，不改动任何预测结果。</p>
              </LabelWithTip>
            </span>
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
                void handleExport();
              }}
            >
              {exporting ? "导出中…" : "导出 CSV"}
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
                ? "该仓库还没有可审查的预测结果。先训练模型，再到预测页跑一次预测。"
                : `加载失败：${error.message}`
            }
            action={
              notReady ? (
                <Button type="primary" onClick={() => goTo({ view: "predict" })}>
                  去预测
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
        <div className="risk-insight-single">
          <SectionCard
            className="risk-insight-card"
            title="优先审查建议"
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
                        <span className="risk-review-prob">
                          {(item.risk_probability * 100).toFixed(0)}%
                        </span>
                        <RiskLevelTag level={item.risk_level} />
                      </button>
                    </li>
                  ))}
                </ol>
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

          actions={
            <>
              <Button type="primary" onClick={() => goTo({ view: "dashboard" })}>
                查看质量趋势
              </Button>
              <Button className="soft-button" onClick={() => goTo({ view: "evaluation" })}>
                查看模型评估
              </Button>
            </>
          }
        />
      )}
    </PageFrame>
  );
}
