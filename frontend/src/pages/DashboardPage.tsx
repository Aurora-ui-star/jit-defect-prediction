import { Alert, Card, Select, Skeleton, Statistic } from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import { fetchRepositories } from "../api/repositories";
import {
  DEFAULT_TREND_MONTHS,
  DEFAULT_TREND_WEEKS,
  TREND_MONTH_OPTIONS,
  TREND_WEEK_OPTIONS,
  fetchTrend,
} from "../api/trend";
import type { Repository, TrendGranularity, TrendResponse } from "../api/types";
import { PageHeading } from "../components/PageHeading";
import { CommitVolumeChart, DefectRateChart } from "../components/charts/TrendCharts";
import { RISK_COLOR } from "../theme/tokens";

interface DashboardPageProps {
  /** 当前选中的仓库；为 null 时本页自动挑第一个已完成的仓库 */
  repositoryId: number | null;
  onSelectRepository: (repositoryId: number) => void;
}

interface LoadError {
  /** 后端错误码既可能是业务字符串，也可能是 HTTP 状态数字 */
  code: string | number;
  message: string;
}

/** 百分比展示：0.1667 → 16.7% */
function percent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

/**
 * 趋势看板（Figma 画框 4）。
 *
 * 上部：仓库与观察窗口选择；
 * 中部：三个指标卡（提交总数 / 缺陷引入比例与环比 / 高风险提交与占比）；
 * 下部：缺陷引入比例折线图 + 各月提交量柱状图。
 */
export function DashboardPage({ repositoryId, onSelectRepository }: DashboardPageProps) {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [granularity, setGranularity] = useState<TrendGranularity>("month");
  const [windowSize, setWindowSize] = useState<number>(DEFAULT_TREND_MONTHS);

  /** 切换粒度时把窗口重置为该粒度的默认值，避免把「24 个月」当成「24 周」用。 */
  const changeGranularity = (next: TrendGranularity) => {
    setGranularity(next);
    setWindowSize(next === "week" ? DEFAULT_TREND_WEEKS : DEFAULT_TREND_MONTHS);
  };
  const [trend, setTrend] = useState<TrendResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<LoadError | null>(null);

  useEffect(() => {
    fetchRepositories(1, 100)
      .then((page) => {
        setRepositories(page.items);
        // 未指定仓库时优先落在已完成的仓库上——只有它才有趋势可看
        if (repositoryId === null) {
          const done = page.items.find((repo) => repo.status === "DONE") ?? page.items[0];
          if (done) onSelectRepository(done.id);
        }
      })
      .catch(() => setRepositories([]));
  }, [repositoryId, onSelectRepository]);

  const loadTrend = useCallback(
    async (id: number, nextGranularity: TrendGranularity, size: number) => {
      setLoading(true);
      setError(null);
      try {
        setTrend(await fetchTrend(id, nextGranularity, size));
      } catch (caught) {
        const apiError = asApiError(caught);
        setTrend(null);
        setError({ code: apiError.code, message: apiError.message });
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    if (repositoryId === null) return;
    void loadTrend(repositoryId, granularity, windowSize);
  }, [repositoryId, granularity, windowSize, loadTrend]);

  const summary = trend?.summary;
  const points = useMemo(() => trend?.points ?? [], [trend]);
  const hasData = points.some((point) => point.commits > 0);
  /**
   * 整个观察周期内一条缺陷引入都没有。
   *
   * 这时折线会贴在 0% 轴上——视觉上与"图表没渲染出来"无法区分，
   * 用户会以为是 bug。所以改为显式说明，而不是画一条看不见的线。
   */
  const noDefect = hasData && points.every((point) => point.defect_commits === 0);

  return (
    <>
      <PageHeading
        title="缺陷引入趋势"
        description="按时间观察缺陷引入比例与提交量变化，判断代码质量走向"
        extra={
          <div className="heading-controls">
            <Select
              value={repositoryId ?? undefined}
              placeholder="选择仓库"
              popupMatchSelectWidth={false}
              className="heading-select heading-select-repo"
              onChange={onSelectRepository}
              options={repositories.map((repo) => ({
                value: repo.id,
                label: `#${repo.id} ${repo.url.replace(/^https?:\/\/github\.com\//, "")}`,
              }))}
            />
              <Select
                value={granularity}
                popupMatchSelectWidth={false}
                className="heading-select heading-select-granularity"
                onChange={changeGranularity}
                options={[
                  { value: "month", label: "按月" },
                  { value: "week", label: "按周" },
                ]}
              />
              <Select
                value={windowSize}
                popupMatchSelectWidth={false}
                className="heading-select heading-select-months"
                onChange={setWindowSize}
                options={(granularity === "week"
                  ? TREND_WEEK_OPTIONS
                  : TREND_MONTH_OPTIONS
                ).map((value) => ({
                  value,
                  label: granularity === "week" ? `近 ${value} 周` : `近 ${value} 个月`,
                }))}
              />
          </div>
        }
      />

      {error && (
        <Alert
          type="error"
          showIcon
          className="dashboard-alert"
          message={
            error.code === "REPOSITORY_NOT_FOUND"
              ? `仓库不存在（${error.code}）：${error.message}`
              : `加载趋势失败：${error.message}`
          }
        />
      )}

      {repositoryId === null && !error && (
        <Card>
          <p className="muted" style={{ margin: 0 }}>
            还没有可分析的仓库。请先在「仓库管理」接入并完成解析，再回来看趋势。
          </p>
        </Card>
      )}

      {repositoryId !== null && (
        <div className="page-stack">
          <div className="metric-grid">
            <Card size="small">
              {loading && !summary ? (
                <Skeleton active paragraph={{ rows: 1 }} title={false} />
              ) : (
                <>
                  <Statistic
                    title="已分析提交总数"
                    value={summary?.total_commits ?? 0}
                    suffix="次"
                  />
                  <p className="metric-note muted">统计周期内已完成特征提取与预测的提交</p>
                </>
              )}
            </Card>

            <Card size="small">
              {loading && !summary ? (
                <Skeleton active paragraph={{ rows: 1 }} title={false} />
              ) : (
                <>
                  <Statistic
                    title="缺陷引入比例"
                    value={((summary?.defect_rate ?? 0) * 100).toFixed(1)}
                    suffix="%"
                    valueStyle={{ color: RISK_COLOR.HIGH }}
                  />
                  <p className="metric-note">
                    {summary === undefined || summary.defect_rate_delta === null ? (
                      <span className="muted">数据不足两个月，暂无环比</span>
                    ) : (
                      <span
                        style={{
                          color:
                            summary.defect_rate_delta > 0 ? RISK_COLOR.HIGH : RISK_COLOR.LOW,
                        }}
                      >
                        {summary.defect_rate_delta > 0 ? "↑" : "↓"}{" "}
                        {Math.abs(summary.defect_rate_delta * 100).toFixed(1)} 个百分点
                        <span className="muted"> 较上月</span>
                      </span>
                    )}
                  </p>
                </>
              )}
            </Card>

            <Card size="small">
              {loading && !summary ? (
                <Skeleton active paragraph={{ rows: 1 }} title={false} />
              ) : (
                <>
                  <Statistic
                    title="高风险提交"
                    value={summary?.high_risk_commits ?? 0}
                    suffix="次"
                  />
                  <p className="metric-note muted">
                    占全部提交 {percent(summary?.high_risk_share ?? 0)}，建议优先审查
                  </p>
                </>
              )}
            </Card>
          </div>

          <Card title="缺陷引入比例趋势" size="small">
            {loading ? (
              <Skeleton active paragraph={{ rows: 4 }} />
            ) : noDefect ? (
              <div className="chart-empty">
                <p className="chart-empty-title">该观察周期内没有标注为缺陷引入的提交</p>
                <p className="chart-empty-desc">
                  {summary?.total_commits ?? 0} 条提交均未命中缺陷引入标注，因此比例恒为
                  0%。这通常意味着 SZZ 标注尚未覆盖这些提交，而非代码质量提升；
                  下方的提交量分布仍可参考。
                </p>
              </div>
            ) : hasData ? (
              <DefectRateChart points={points} />
            ) : (
              <p className="muted" style={{ margin: 0 }}>
                该仓库暂无提交数据，无法绘制趋势。
              </p>
            )}
          </Card>

          <Card title="各月提交总数" size="small">
            {loading ? (
              <Skeleton active paragraph={{ rows: 4 }} />
            ) : hasData ? (
              <CommitVolumeChart points={points} />
            ) : (
              <p className="muted" style={{ margin: 0 }}>
                该仓库暂无提交数据，无法绘制分布。
              </p>
            )}
          </Card>

          <p className="form-hint">
            提交数与缺陷引入量按月聚合；缺陷引入依据 SZZ 标注结果，尚未标注的提交不计入
            缺陷引入。高风险提交指模型判定为高风险的提交。
          </p>
        </div>
      )}
    </>
  );
}
