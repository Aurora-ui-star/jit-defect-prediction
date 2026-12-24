import { App as AntApp, Button, Select } from "antd";
import { useCallback, useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import {
  REPOSITORY_CANCEL_READY,
  cancelRepository,
  createRepository,
  deleteRepository,
  fetchRepositories,
} from "../api/repositories";
import type { Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { goTo } from "../state/consoleState";
import { loadRepositories } from "../state/repositories";
import type { FeatureSetChoice } from "../utils/featureSet";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import { RepositoryForm } from "../components/RepositoryForm";
import { RepositoryTable } from "../components/RepositoryTable";
import { StateHint } from "../components/StateHint";
import { LabelRateChart, LabelRateTip } from "../components/charts/LabelRateChart";
import { LabelWithTip } from "../components/HelpTip";
import { fetchLabelStats } from "../api/samples";
import type { LabelStats } from "../api/samples";
import {
  POLL_INTERVAL_MS,
  POLL_MAX_TIMES,
  hasPendingRepositories,
  isFormValid,
  parseMaxCommits,
  validateRepositoryForm,
} from "../utils/repositories";
import type { RepositoryFormErrors } from "../utils/repositories";

/** 把后端错误码映射为表单字段级提示；无对应字段时返回空对象。 */
function toFieldErrors(code: string, message: string): RepositoryFormErrors {
  switch (code) {
    case ERROR_CODES.INVALID_URL:
      return { url: message };
    case ERROR_CODES.MAX_COMMITS_OUT_OF_RANGE:
      return { max_commits: message };
    default:
      return {};
  }
}

/**
 * 仓库管理页（任务 8.1）。
 *
 * 提供仓库接入表单与仓库列表，并在存在未完成仓库时轮询进度——
 * 让评审员能看到解析从 QUEUED 经 RUNNING 走到 DONE，而不是刷新页面等结果。
 */
export function RepositoryListPage() {
  const { modal, message } = AntApp.useApp();
  /** 点「查看风险」直接跳到该仓库的风险列表；URL 一改，页面自然切换。 */
  const openRiskList = (repositoryId: number) => {
    goTo({ view: "risks", repo: repositoryId });
  };

  const [items, setItems] = useState<Repository[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<RepositoryFormErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [trendRepositoryId, setTrendRepositoryId] = useState<number | null>(null);
  const [labelStats, setLabelStats] = useState<LabelStats | null>(null);
  const [labelStatsError, setLabelStatsError] = useState<string | null>(null);
  /** 轮询是否因达到时长上限而停止；停止后不再自动刷新，由用户手动刷新。 */
  const [pollStopped, setPollStopped] = useState(false);
  /** 当前这轮轮询已触发的次数，用于判断是否到达上限。 */
  const pollCountRef = useRef(0);

  /** 记住组件是否已卸载，避免轮询在卸载后回写状态。 */
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
    };
  }, []);

  /** 拉取一次列表；silent 为 true 时不显示加载态（轮询用）。 */
  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const page = await fetchRepositories();
      if (!aliveRef.current) return;
      setItems(page.items);
      setLoadError(null);
    } catch (cause: unknown) {
      if (!aliveRef.current) return;
      setLoadError(asApiError(cause).message);
    } finally {
      if (aliveRef.current && !silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const readyRepositories = items.filter((repo) => repo.status === "DONE");

  useEffect(() => {
    const ready = items.filter((repo) => repo.status === "DONE");
    if (ready.length === 0) {
      setTrendRepositoryId(null);
      setLabelStats(null);
      setLabelStatsError(null);
      return;
    }
    setTrendRepositoryId((current) =>
      current !== null && ready.some((repo) => repo.id === current)
        ? current
        : ready[0].id,
    );
  }, [items]);

  useEffect(() => {
    if (trendRepositoryId === null) return;
    let cancelled = false;
    setLabelStatsError(null);
    fetchLabelStats(trendRepositoryId, "year")
      .then((data) => {
        if (!cancelled) setLabelStats(data);
      })
      .catch((cause) => {
        if (!cancelled) {
          setLabelStats(null);
          setLabelStatsError(asApiError(cause).message);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [trendRepositoryId]);

  // 进度轮询：有未完成仓库时定时刷新，全部进入终态后自动停止。
  // 依赖 items 本身，状态变化会重建定时器；用 silent 拉取避免轮询期间闪烁加载态。
  // 另设时长上限：仓库永久停在 QUEUED 时「全部终态」永不成立，没有上限就会一直请求。
  useEffect(() => {
    if (!hasPendingRepositories(items)) {
      pollCountRef.current = 0;
      setPollStopped(false);
      return;
    }
    if (pollStopped) return;

    const timer = window.setInterval(() => {
      pollCountRef.current += 1;
      if (pollCountRef.current >= POLL_MAX_TIMES) {
        window.clearInterval(timer);
        setPollStopped(true);
        return;
      }
      void load(true);
    }, POLL_INTERVAL_MS);

    return () => window.clearInterval(timer);
  }, [items, load, pollStopped]);

  const handleSubmit = async (input: {
    url: string;
    maxCommits: string;
    featureSets: FeatureSetChoice[];
    skipLabeling: boolean;
  }) => {
    setSubmitError(null);

    const errors = validateRepositoryForm(input);
    setFieldErrors(errors);
    if (!isFormValid(errors)) return;

    setSubmitting(true);
    try {
      await createRepository({
        url: input.url.trim(),
        max_commits: parseMaxCommits(input.maxCommits),
        feature_sets: input.featureSets,
        skip_labeling: input.skipLabeling,
      });
      if (!aliveRef.current) return;
      // 不把新仓库插入本地列表，直接重新拉取以拿到后端的初始状态
      await load();
      // 顺带刷新全站共用的仓库缓存，否则数据集页的下拉里看不到刚接入的仓库
      void loadRepositories(true);
    } catch (cause: unknown) {
      if (!aliveRef.current) return;
      const apiError = asApiError(cause);
      const mapped = toFieldErrors(String(apiError.code), apiError.message);
      if (Object.keys(mapped).length > 0) {
        setFieldErrors(mapped);
      } else {
        setSubmitError(apiError.message);
      }
    } finally {
      if (aliveRef.current) setSubmitting(false);
    }
  };

  /**
   * 重新分析某个仓库。
   *
   * 复用 API-01：后端对「已存在且非运行中」的仓库是复用记录并重新排队
   * （reused=True），语义正好等于「同步 / 重新连接」，无需新增接口。
   * 运行中的仓库后端会返回 REPO_ALREADY_ANALYZING，这里静默忽略即可——
   * 它本来就已经在队列里了。
   */
  const handleResync = async (repositoryId: number) => {
    const target = items.find((repo) => repo.id === repositoryId);
    if (!target) return;
    try {
      await createRepository({
        url: target.url,
        max_commits: target.max_commits,
        // feature_sets 缺失（旧接口/旧数据）时不传，由后端复用既有口径
        ...(target.feature_sets ? { feature_sets: target.feature_sets } : {}),
      });
      await load(true);
    } catch (cause) {
      const apiError = asApiError(cause);
      if (apiError.code === ERROR_CODES.REPO_ALREADY_ANALYZING) return;
      setSubmitError(apiError.message);
    }
  };

  /**
   * 停止正在进行的分析。
   *
   * 用确认弹窗而不是直接执行：停止会让这次分析半途而废，虽然已入库的提交会保留，
   * 但下次同步要重新排队，属于用户会后悔的动作。
   *
   * `REPOSITORY_CANCEL_READY` 现在是 true（PR #89 已实现接口），
   * 保留这个判断是为了在后端回滚时能一句话关掉，不至于点了报错。
   */
  const handleCancel = (repositoryId: number) => {
    const target = items.find((repo) => repo.id === repositoryId);
    if (!target) return;

    if (!REPOSITORY_CANCEL_READY) {
      modal.info({
        title: "停止分析需要后端支持",
        content:
          "前端已就绪，后端还缺 POST /repositories/{id}/cancel 接口。在此之前可以等它跑完，或者直接移除仓库再重新接入。",
        okText: "知道了",
      });
      return;
    }

    modal.confirm({
      title: "停止这次分析？",
      content:
        "已经解析并入库的提交会保留，不会丢失。停止后这个仓库回到待分析状态，下次同步会重新排队。",
      okText: "停止分析",
      cancelText: "继续分析",
      onOk: async () => {
        try {
          const result = await cancelRepository(repositoryId);
          message.success(
            `已停止分析，保留 ${result.kept_commits} 条提交`,
          );
          await load(true);
        } catch (cause) {
          setSubmitError(asApiError(cause).message);
        }
      },
    });
  };

  const handleDelete = (repositoryId: number) => {
    const target = items.find((repo) => repo.id === repositoryId);
    if (!target) return;
    modal.confirm({
      title: "删除这个仓库？",
      content:
        "该操作会删除仓库下的提交、特征、预测结果和模型产物，且无法撤销。",
      okText: "确认删除",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await deleteRepository(repositoryId);
          message.success("仓库及其关联数据已删除");
          await load(true);
        } catch (cause) {
          message.error(`删除失败：${asApiError(cause).message}`);
          throw cause;
        }
      },
    });
  };

  const pendingCount = items.filter(
    (repo) => repo.status === "QUEUED" || repo.status === "RUNNING",
  ).length;
  const readyCount = items.filter((repo) => repo.status === "DONE").length;
  const firstReadyRepository = items.find((repo) => repo.status === "DONE") ?? null;
  const totalCommits = items.reduce((sum, repo) => sum + repo.commits, 0);
  const totalHighRisk = items.reduce((sum, repo) => sum + repo.high_risk_commits, 0);

  return (
    <PageFrame
        eyebrow="接入与分析"
        title="仓库管理"

        actions={
          <div className="heading-action-group">
            {items.length > 0 && (
              <span className="heading-status" role="status">
                {pendingCount === 0
                  ? "分析任务已全部结束"
                  : pollStopped
                    ? `${pendingCount} 个仍在排队或解析中 · 自动刷新已停止，可点「刷新列表」查看最新状态`
                    : `${pendingCount} 个解析中 · 每 ${POLL_INTERVAL_MS / 1000} 秒自动刷新`}
              </span>
            )}
            <Button
              className="soft-button"
              onClick={() => {
                // 手动刷新视为用户重新开始关注：重置轮询计数与停止标记，
                // 否则一旦自动刷新到点停止，就只能靠反复手点。
                pollCountRef.current = 0;
                setPollStopped(false);
                void load();
              }}
              disabled={loading}
            >
              刷新列表
            </Button>
          </div>
        }
      >

      {items.length > 0 && (
        <div className="overview-grid ui-kpi-grid">
          <div className="overview-card ui-kpi">
            <span className="overview-label ui-kpi-label">接入总数</span>
            <strong className="ui-kpi-value">{items.length}</strong>
            <span className="overview-note ui-kpi-hint">个代码仓库</span>
          </div>
          <div className="overview-card ui-kpi">
            <span className="overview-label ui-kpi-label">就绪仓库</span>
            <strong className="ui-kpi-value">{readyCount}</strong>
            <span className="overview-note ui-kpi-hint">
              {totalCommits.toLocaleString()} 条提交已解析
            </span>
          </div>
          <div className="overview-card overview-card--danger ui-kpi is-danger">
            <span className="overview-label ui-kpi-label">有缺陷提交</span>
            <strong className="ui-kpi-value">{totalHighRisk}</strong>
            <span className="overview-note ui-kpi-hint">建议优先安排评审</span>
          </div>
        </div>
      )}

      <SectionCard className="repo-form-card intake-card">
        <div className="intake-head">
          <div>
            <span className="section-kicker">新建分析任务</span>
            <h2>接入一个仓库</h2>
            <p>提交公开 GitHub 仓库地址，后台会排队完成克隆、解析与风险评估。</p>
          </div>
          <span className="intake-badge">PUBLIC GIT</span>
        </div>
        <RepositoryForm
          submitting={submitting}
          onSubmit={(input) => {
            void handleSubmit(input);
          }}
          serverErrors={fieldErrors}
          errorMessage={submitError}
        />
      </SectionCard>

      <SectionCard
        title="已接入仓库"
        extra={
          items.length > 0 ? <span className="panel-kicker">共 {items.length} 个</span> : undefined
        }
      >
        {loading && <StateHint kind="loading" message="正在加载仓库列表…" />}

        {!loading && loadError && (
          <StateHint
            kind="error"
            message={loadError}
            action={
              <Button type="primary" onClick={() => void load()}>
                重新加载
              </Button>
            }
          />
        )}

        {!loading && !loadError && items.length === 0 && (
          <StateHint
            kind="empty"
            message="还没有接入任何仓库。在上方填写公开仓库地址，即可开始首次分析。"
          />
        )}

        {!loading && !loadError && items.length > 0 && (
          <RepositoryTable
            items={items}
            onOpenRiskList={openRiskList}
            onResync={(id) => {
              void handleResync(id);
            }}
            onCancel={handleCancel}
            onDelete={handleDelete}
          />
        )}
      </SectionCard>

      {readyRepositories.length > 0 && (
        <SectionCard
          title={
            <LabelWithTip label="按年正例率" title="这张图在回答什么">
              <LabelRateTip />
            </LabelWithTip>
          }
          extra={
            <Select
              aria-label="选择趋势仓库"
              style={{ minWidth: 220 }}
              value={trendRepositoryId ?? undefined}
              onChange={(value) => setTrendRepositoryId(value)}
              options={readyRepositories.map((repo) => ({
                value: repo.id,
                label: formatRepositoryLabel(repo),
              }))}
            />
          }
        >
          {labelStatsError ? (
            <StateHint kind="error" message={`按年正例率加载失败：${labelStatsError}`} />
          ) : labelStats && Array.isArray(labelStats.buckets) && labelStats.buckets.length > 0 ? (
            <LabelRateChart buckets={labelStats.buckets} />
          ) : (
            <StateHint kind="empty" message="该仓库暂无按年的标签统计。" />
          )}
        </SectionCard>
      )}

      {firstReadyRepository && (
        <WorkflowNext
          step="01 · 数据准备"
          title="仓库解析完成，先检查样本质量"

          actions={
            <>
              <Button
                type="primary"
                onClick={() =>
                  goTo({ view: "datasets", repo: firstReadyRepository.id })
                }
              >
                检查数据集
              </Button>
              <Button
                className="soft-button"
                onClick={() =>
                  goTo({ view: "risks", repo: firstReadyRepository.id })
                }
              >
                查看风险提交
              </Button>
            </>
          }
        />
      )}
    </PageFrame>
  );
}
