import { Alert, Button, Card, Segmented, Select, Skeleton } from "antd";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import { fetchModuleDistribution } from "../api/distribution";
import { ERROR_CODES } from "../api/errors";
import { fetchRepositories } from "../api/repositories";
import {
  DEFAULT_TREND_MONTHS,
  DEFAULT_TREND_WEEKS,
  TREND_MONTH_OPTIONS,
  TREND_WEEK_OPTIONS,
  fetchTrend,
} from "../api/trend";
import type {
  ModuleRiskItem,
  Repository,
  TrendGranularity,
  TrendResponse,
} from "../api/types";
import { PageHeading } from "../components/PageHeading";
import { StateHint } from "../components/StateHint";
import { ModuleDistributionChart } from "../components/charts/ModuleDistributionChart";
import { CommitVolumeChart, DefectRateChart } from "../components/charts/TrendCharts";
import { RISK_COLOR } from "../theme/tokens";

interface DashboardPageProps {
  /** 当前选中的仓库；为 null 时自动挑第一个已完成的仓库 */
  repositoryId: number | null;
  onSelectRepository: (repositoryId: number) => void;
  /**
   * 图表下钻：点某个时间桶时回调，带上桶标识与当前粒度。
   *
   * 粒度要一起传——同一个桶标识在不同粒度下含义不同
   * （`2026-05` 按月是整月，按周根本解析不了）。
   */
  onDrillPeriod?: (period: string, granularity: TrendGranularity) => void;
  /** 图表下钻：点某个模块时回调，传完整模块名。 */
  onDrillModule?: (module: string) => void;
  /**
   * 「高风险提交」指标卡被点击：跳到风险列表并只筛高风险。
   *
   * 那张卡上写着「123 次 · 占全部提交 39.1% · 建议优先审查」，
   * 用户看完的第一反应就是「是哪 123 条」——卡片不给入口，
   * 就得自己切到风险列表再手动挑等级，中间的意图断掉了。
   */
  onDrillHighRisk?: () => void;
}

interface LoadError {
  code: string | number;
  message: string;
}

interface MetricCardProps {
  label: string;
  value: ReactNode;
  suffix?: string;
  note: ReactNode;
  tone: "blue" | "red" | "green";
  marker: string;
  loading?: boolean;
  /**
   * 提供时整张卡片成为可点入口。
   *
   * 换成 `<button>` 包裹会丢掉 antd Card 的背景与内边距，导致这张卡
   * 与旁边两张长得不一样（实测过：白底消失、文字贴边）。所以保留 Card，
   * 用 `role="button"` + `tabIndex` + `onKeyDown` 补齐可访问性——
   * 三者缺一不可，只加 onClick 的话键盘用户根本用不了。
   */
  onClick?: () => void;
}

function percent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

function MetricCard({
  label,
  value,
  suffix,
  note,
  tone,
  marker,
  loading = false,
  onClick,
}: MetricCardProps) {
  const body = (
    <>
      <div className="metric-card-head">
        <span className="metric-card-label">{label}</span>
        <span className="metric-card-marker" aria-hidden="true">
          {marker}
        </span>
      </div>
      {loading ? (
        <Skeleton active paragraph={{ rows: 1 }} title={false} />
      ) : (
        <>
          <div className="metric-card-value">
            {value}
            {suffix && <span className="metric-card-suffix">{suffix}</span>}
          </div>
          <div className="metric-card-note">{note}</div>
        </>
      )}
    </>
  );

  if (!onClick) {
    return <Card className={`metric-card metric-card--${tone}`}>{body}</Card>;
  }

  return (
    <Card
      className={`metric-card metric-card--${tone} metric-card--action`}
      onClick={onClick}
      role="button"
      tabIndex={0}
      aria-label={`${label} ${value}${suffix ?? ""}，点击查看对应的提交列表`}
      onKeyDown={(event) => {
        // 只响应 Enter 与 Space：按下 Tab、方向键不该触发跳转。
        // Space 要 preventDefault，否则页面会先被滚动一下。
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onClick();
        }
      }}
    >
      {body}
    </Card>
  );
}

function repoLabel(repo: Repository): string {
  return repo.url.replace(/^https?:\/\/github\.com\//, "").replace(/\.git$/, "");
}

/**
 * 趋势概览页。
 *
 * 以“观察窗口 → 关键指标 → 趋势结构”的顺序组织信息，月/周粒度共用同一
 * 套视觉和接口契约。图表的空数据、全零缺陷、未选择仓库分别给出不同提示，
 * 避免把“数据尚未标注”误读成“质量变好”。
 */
export function DashboardPage({
  repositoryId,
  onSelectRepository,
  onDrillPeriod,
  onDrillModule,
  onDrillHighRisk,
}: DashboardPageProps) {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repositoriesError, setRepositoriesError] = useState<string | null>(null);
  const [granularity, setGranularity] = useState<TrendGranularity>("month");
  const [windowSize, setWindowSize] = useState<number>(DEFAULT_TREND_MONTHS);
  const [trend, setTrend] = useState<TrendResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<LoadError | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  // 模块分布与趋势是两条独立的统计：前者不随粒度/窗口变化，只随仓库变化，
  // 所以单独维护状态，避免粒度切换时把模块图也一起闪成骨架屏。
  const [modules, setModules] = useState<ModuleRiskItem[]>([]);
  const [modulesLoading, setModulesLoading] = useState(false);
  const [modulesError, setModulesError] = useState<LoadError | null>(null);

  const windowOptions =
    granularity === "week" ? TREND_WEEK_OPTIONS : TREND_MONTH_OPTIONS;

  useEffect(() => {
    let cancelled = false;
    fetchRepositories(1, 100)
      .then((page) => {
        if (cancelled) return;
        setRepositories(page.items);
        setRepositoriesError(null);
        if (repositoryId === null) {
          const done = page.items.find((repo) => repo.status === "DONE") ?? page.items[0];
          if (done) onSelectRepository(done.id);
        }
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        setRepositories([]);
        setRepositoriesError(asApiError(caught).message);
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, onSelectRepository]);

  useEffect(() => {
    if (repositoryId === null) {
      setTrend(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchTrend(repositoryId, granularity, windowSize)
      .then((result) => {
        if (!cancelled) setTrend(result);
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        const apiError = asApiError(caught);
        setTrend(null);
        setError({ code: apiError.code, message: apiError.message });
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, granularity, windowSize, reloadKey]);

  // 模块分布：只依赖仓库与刷新键。粒度/窗口切换不该让它重新请求。
  useEffect(() => {
    if (repositoryId === null) {
      setModules([]);
      setModulesError(null);
      return;
    }
    let cancelled = false;
    setModulesLoading(true);
    setModulesError(null);
    fetchModuleDistribution(repositoryId)
      .then((result) => {
        // `?? []`：真实后端必返回数组，但滚动发布期间旧版本可能没有该字段，
        // 缺字段时按「无数据」展示，而不是让 `modules.length` 抛错白屏
        if (!cancelled) setModules(result.modules ?? []);
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        const apiError = asApiError(caught);
        setModules([]);
        setModulesError({ code: apiError.code, message: apiError.message });
      })
      .finally(() => {
        if (!cancelled) setModulesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, reloadKey]);

  const summary = trend?.summary;
  const points = useMemo(() => trend?.points ?? [], [trend]);
  const hasData = points.some((point) => point.commits > 0);
  const noDefect = hasData && points.every((point) => point.defect_commits === 0);
  const selectedRepository =
    repositories.find((repo) => repo.id === repositoryId) ?? null;
  const periodLabel = granularity === "week" ? "周" : "月";

  const changeGranularity = (next: string | number) => {
    const value = next as TrendGranularity;
    setGranularity(value);
    setWindowSize(
      value === "week" ? DEFAULT_TREND_WEEKS : DEFAULT_TREND_MONTHS,
    );
  };

  return (
    <>
      <PageHeading
        eyebrow="质量洞察"
        title="缺陷引入趋势"
        description="从时间维度观察缺陷引入率、提交活跃度与高风险占比，判断代码质量是在改善还是退化。"
        extra={
          <Button
            className="soft-button"
            onClick={() => setReloadKey((value) => value + 1)}
            disabled={repositoryId === null || loading}
          >
            刷新数据
          </Button>
        }
      />

      <section className="control-strip" aria-label="趋势筛选条件">
        <div className="control-cluster">
          <label className="control-label" htmlFor="trend-repository">
            分析仓库
          </label>
          <Select
            id="trend-repository"
            value={repositoryId ?? undefined}
            placeholder="选择仓库"
            popupMatchSelectWidth={false}
            className="control-select control-select-repo"
            onChange={onSelectRepository}
            options={repositories.map((repo) => ({
              value: repo.id,
              label: `#${repo.id} ${repoLabel(repo)}`,
            }))}
          />
        </div>

        <div className="control-divider" aria-hidden="true" />

        <div className="control-cluster">
          <span className="control-label">时间粒度</span>
          <Segmented
            value={granularity}
            className="granularity-switch"
            onChange={changeGranularity}
            options={[
              { label: "按月", value: "month" },
              { label: "按周", value: "week" },
            ]}
          />
        </div>

        <div className="control-cluster control-cluster-compact">
          <span className="control-label">观察窗口</span>
          <Select
            value={windowSize}
            popupMatchSelectWidth={false}
            className="control-select"
            onChange={setWindowSize}
            options={windowOptions.map((value) => ({
              value,
              label: granularity === "week" ? `近 ${value} 周` : `近 ${value} 个月`,
            }))}
          />
        </div>

        {selectedRepository && (
          <div className="control-context" title={selectedRepository.url}>
            <span className="control-context-dot" aria-hidden="true" />
            <span>{repoLabel(selectedRepository)}</span>
            <span className="control-context-meta">
              {selectedRepository.commits.toLocaleString()} commits
            </span>
          </div>
        )}
      </section>

      {(repositoriesError || error) && (
        <Alert
          type="error"
          showIcon
          className="dashboard-alert"
          message={
            error
              ? error.code === "REPOSITORY_NOT_FOUND"
                ? `仓库不存在（${error.code}）：${error.message}`
                : `加载趋势失败：${error.message}`
              : `仓库列表加载失败：${repositoriesError}`
          }
        />
      )}

      {repositoryId === null && !repositoriesError && (
        <Card className="panel-card">
          <StateHint
            kind="empty"
            message="还没有可分析的仓库。请先在「仓库管理」接入并完成解析，再回来查看趋势。"
          />
        </Card>
      )}

      {repositoryId !== null && !error && (
        <div className="page-stack dashboard-stack">
          <div className="metric-grid">
            <MetricCard
              label="已分析提交总数"
              value={summary?.total_commits ?? 0}
              suffix="次"
              note={<span className="muted">当前观察窗口内已完成特征提取与预测的提交</span>}
              tone="blue"
              marker="Σ"
              loading={loading && !summary}
            />
            <MetricCard
              label="缺陷引入比例"
              value={percent(summary?.defect_rate ?? 0)}
              note={
                summary === undefined || summary.defect_rate_delta === null ? (
                  <span className="muted">数据不足两期，暂无环比</span>
                ) : (
                  <span
                    style={{
                      color:
                        summary.defect_rate_delta > 0
                          ? RISK_COLOR.HIGH
                          : RISK_COLOR.LOW,
                    }}
                  >
                    {summary.defect_rate_delta > 0 ? "↑" : "↓"}{" "}
                    {Math.abs(summary.defect_rate_delta * 100).toFixed(1)} 个百分点
                    <span className="muted"> 较上{periodLabel}</span>
                  </span>
                )
              }
              tone="red"
              marker="!"
              loading={loading && !summary}
            />
            <MetricCard
              label="高风险提交"
              value={summary?.high_risk_commits ?? 0}
              suffix="次"
              note={
                <span className="muted">
                  占全部提交 {percent(summary?.high_risk_share ?? 0)}，建议优先审查
                </span>
              }
              tone="green"
              marker="↗"
              loading={loading && !summary}
              // 0 条时不给入口：点进去只会看到空列表，比不给更困惑
              onClick={
                onDrillHighRisk && (summary?.high_risk_commits ?? 0) > 0
                  ? onDrillHighRisk
                  : undefined
              }
            />
          </div>

          <div className="dashboard-chart-grid">
            <Card
              className="panel-card chart-panel chart-panel-primary"
              title="缺陷引入率"
              extra={<span className="panel-kicker">按{periodLabel}观察</span>}
            >
              {loading ? (
                <Skeleton active paragraph={{ rows: 6 }} />
              ) : noDefect ? (
                <div className="chart-empty">
                  <p className="chart-empty-title">
                    该观察周期内没有标注为缺陷引入的提交
                  </p>
                  <p className="chart-empty-desc">
                    {summary?.total_commits ?? 0} 条提交均未命中缺陷引入标注，因此比例恒为
                    0%。这通常意味着 SZZ 标注尚未覆盖这些提交，而非代码质量提升；
                    下方的提交量分布仍可参考。
                  </p>
                </div>
              ) : hasData ? (
                <DefectRateChart
                  points={points}
                  onSelectPeriod={
                    onDrillPeriod
                      ? (period) => onDrillPeriod(period, granularity)
                      : undefined
                  }
                />
              ) : (
                <StateHint kind="empty" message="该仓库暂无提交数据，无法绘制趋势。" />
              )}
            </Card>

            <Card
              className="panel-card chart-panel"
              title="提交活跃度"
              extra={<span className="panel-kicker">各{periodLabel}提交数</span>}
            >
              {loading ? (
                <Skeleton active paragraph={{ rows: 6 }} />
              ) : hasData ? (
                <CommitVolumeChart
                  points={points}
                  onSelectPeriod={
                    onDrillPeriod
                      ? (period) => onDrillPeriod(period, granularity)
                      : undefined
                  }
                />
              ) : (
                <StateHint kind="empty" message="该仓库暂无提交数据，无法绘制分布。" />
              )}
            </Card>
          </div>

          <Card
            className="panel-card chart-panel"
            title="按模块的风险分布"
            extra={<span className="panel-kicker">条长=提交数 · 颜色=高风险占比</span>}
          >
            {modulesLoading ? (
              <Skeleton active paragraph={{ rows: 6 }} />
            ) : modulesError?.code === ERROR_CODES.PREDICTION_NOT_READY ? (
              <StateHint
                kind="empty"
                message="尚无生效模型，无法统计各模块的风险分布。训练并登记一个模型后即可查看。"
              />
            ) : modulesError ? (
              <StateHint kind="error" message={`模块分布加载失败：${modulesError.message}`} />
            ) : modules.length === 0 ? (
              <div className="chart-empty">
                <p className="chart-empty-title">该仓库暂无模块维度数据</p>
                <p className="chart-empty-desc">
                  模块取自变更文件路径的第一段目录，只统计当前生效模型已预测的提交。
                  若仓库是在此功能上线前解析的，重新分析一次即可回填模块信息。
                </p>
              </div>
            ) : (
              <ModuleDistributionChart modules={modules} onSelectModule={onDrillModule} />
            )}
          </Card>

          <p className="form-hint dashboard-footnote">
            提交数与缺陷引入量按{periodLabel}聚合；缺陷引入依据 SZZ 标注结果，
            尚未标注的提交不计入缺陷引入。高风险提交只统计当前生效模型的预测。
          </p>
        </div>
      )}
    </>
  );
}
