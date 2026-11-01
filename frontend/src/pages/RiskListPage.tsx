import { App as AntApp, Button, Card, Select, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import { DEFAULT_PAGE_SIZE, exportRiskList, fetchRiskPredictions } from "../api/predictions";
import { fetchModuleDistribution } from "../api/distribution";
import { fetchRepositories } from "../api/repositories";
import { fetchTrend } from "../api/trend";
import type {
  Repository,
  RiskPredictionItem,
  RiskPredictionPage,
  RiskSort,
  TrendGranularity,
} from "../api/types";
import { PageHeading } from "../components/PageHeading";
import { TablePagination } from "../components/TablePagination";
import { ProbabilityBar } from "../components/ProbabilityBar";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { StateHint } from "../components/StateHint";
import { sanitizeFilename, saveBlob } from "../utils/download";
import { formatAuthor, formatDateTime } from "../utils/format";
import { periodLabel } from "../utils/period";
import { parseRiskLevel } from "../utils/risk";
import type { RiskLevel } from "../utils/risk";
import {
  DEFAULT_RISK_SORT,
  EMPTY_MESSAGES,
  RISK_LEVEL_OPTIONS,
  RISK_SORT_OPTIONS,
  emptyKindOf,
} from "../utils/riskList";

interface RiskListPageProps {
  /** 初始选中的仓库；为 null 时由本页自动挑第一个已完成的仓库 */
  initialRepositoryId: number | null;
  /** 用户在本页切换仓库时通知外部（用于同步 URL） */
  onRepositoryChange: (repositoryId: number) => void;
  /** 点击某条提交时回调；未提供时列表保持只读。 */
  onSelectCommit?: (commitHash: string) => void;
  /**
   * 初始风险等级（仓库管理页点「高风险提交」时带入 HIGH）。
   *
   * 只在挂载时读一次，之后由页内的 level state 接管；
   * 配合 App 里的 `key` 重挂载，换筛选时会重新初始化。
   */
  initialRiskLevel?: string | null;
  /**
   * 初次的模块/时间筛选取值（来自趋势图下钻，或从地址栏回填）。
   *
   * 只在挂载时读一次作为控件的初始值，之后由页内 state 接管 ——
   * 用户进入列表后要能像调任何其它筛选一样增删取值，而不是被锁死在下钻结果里。
   * 配合 App 的 `key` 重挂载，下钻条件变化时会重新初始化。
   */
  drilldown?: DrilldownFilter;
  /** 用户在页内切换筛选时通知外部（写回地址栏） */
  onFiltersChange?: (filters: PageFilters) => void;
}

/**
 * 模块与时间筛选的取值集合。
 *
 * 为什么是数组而不是单个字符串：这两个维度在界面上是**多选控件**，
 * 用户要能同时看「ssh.apache 和 pgm」两个模块、或「5 月和 6 月」两个月。
 * 趋势图下钻只是往这个集合里塞一个初始值，之后用户可以自由增删。
 */
export interface DrilldownFilter {
  modules?: string[];
  periods?: string[];
  granularity?: TrendGranularity;
}

/** 需要写回地址栏的筛选集（不含仓储外的分页）。 */
export interface PageFilters extends DrilldownFilter {
  riskLevel?: RiskLevel;
  sort?: RiskSort;
}

interface ListError {
  code: string;
  message: string;
}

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
export function RiskListPage({
  initialRepositoryId,
  onRepositoryChange,
  onSelectCommit,
  initialRiskLevel,
  drilldown,
  onFiltersChange,
}: RiskListPageProps) {
  // 导出成功/失败用消息提示，避免在表格上方插一条持久横幅
  const { message } = AntApp.useApp();

  const [level, setLevel] = useState<RiskLevel | null>(() => {
    // 从仓库管理页「高风险提交」点进来时带的是 HIGH。
    // 这里只在取值合法时采用，地址栏被手改成垃圾值不会让页面炸掉。
    const raw = initialRiskLevel;
    return raw === "HIGH" || raw === "MEDIUM" || raw === "LOW" ? raw : null;
  });
  const [sort, setSort] = useState<RiskSort>(DEFAULT_RISK_SORT);
  // 模块与时间筛选留在本页：它们既是下钻的落地处，也是用户可以随手改的筛选。
  // 初始值来自下钻（或地址栏），之后归本页管。
  const [modules, setModules] = useState<string[]>(drilldown?.modules ?? []);
  const [periods, setPeriods] = useState<string[]>(drilldown?.periods ?? []);
  const [granularity, setGranularity] = useState<TrendGranularity>(
    drilldown?.granularity ?? "month",
  );
  const [page, setPage] = useState(1);
  const [size, setSize] = useState<number>(DEFAULT_PAGE_SIZE);

  const [data, setData] = useState<RiskPredictionPage | null>(null);
  const [error, setError] = useState<ListError | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  // 仓库选择由本页持有：仓库是筛选栏第一项，不该要求外部先选好
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repositoryId, setRepositoryId] = useState<number | null>(initialRepositoryId);

  useEffect(() => {
    let cancelled = false;
    fetchRepositories(1, 100)
      .then((page) => {
        if (cancelled) return;
        setRepositories(page.items);
        if (initialRepositoryId === null) {
          // 未指定时优先落在已完成的仓库——只有它才可能有预测结果
          const done = page.items.find((repo) => repo.status === "DONE") ?? page.items[0];
          if (done) {
            setRepositoryId(done.id);
            onRepositoryChange(done.id);
          }
        }
      })
      .catch(() => {
        if (!cancelled) setRepositories([]);
      });
    return () => {
      cancelled = true;
    };
  }, [initialRepositoryId, onRepositoryChange]);

  // 模块选项：取该仓库的风险分布（与趋势页「按模块的风险分布」同一份数据）。
  // 选项必须来自真实数据而不是写死：换仓库时模块全变，写死的列表会筛出空集。
  const [moduleOptions, setModuleOptions] = useState<string[]>([]);
  useEffect(() => {
    if (repositoryId === null) {
      setModuleOptions([]);
      return;
    }
    let cancelled = false;
    fetchModuleDistribution(repositoryId)
      .then((result) => {
        if (cancelled) return;
        setModuleOptions(result.modules.map((item) => item.module));
      })
      .catch(() => {
        // 仓库还没有预测结果时这个接口也会失败，选项留空即可——
        // 此时列表本身会显示「尚无预测结果」，不需要再叠一条错误
        if (!cancelled) setModuleOptions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, reloadKey]);

  // 时间桶选项：与趋势图用同一个接口、同一套桶边界，点选的桶名与图表完全一致。
  // 粒度变了要重新取——`2026-05` 与 `2026-W18` 是两套标识，不能混用。
  const [periodOptions, setPeriodOptions] = useState<string[]>([]);
  useEffect(() => {
    if (repositoryId === null) {
      setPeriodOptions([]);
      return;
    }
    let cancelled = false;
    fetchTrend(repositoryId, granularity)
      .then((result) => {
        if (cancelled) return;
        setPeriodOptions(result.points.map((point) => point.period));
      })
      .catch(() => {
        if (!cancelled) setPeriodOptions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, granularity, reloadKey]);

  useEffect(() => {
    // 还没有可用仓库时不要发预测请求，否则会打到一个不存在的 id 上
    if (repositoryId === null) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchRiskPredictions(repositoryId, {
      sort,
      risk_level: level ?? undefined,
      // 模块/时间筛选原样带给后端；桶标识→时间范围的换算由后端做
      module: modules,
      period: periods,
      granularity,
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
  }, [repositoryId, sort, level, modules, periods, granularity, page, size, reloadKey]);

  /**
   * 把当前全部筛选汇报给外部（App 会写进地址栏）。
   *
   * 每次改动都把**完整集合**传出去，而不是只传「这次改了哪个」：
   * 只传增量的话，App 得自己合并状态，漏合并一个字段就会出现
   * 「地址栏少了模块筛选、刷新后条数变了」这种极难复现的问题。
   */
  const emitFilters = (next: {
    riskLevel?: RiskLevel | null;
    sort?: RiskSort;
    modules?: string[];
    periods?: string[];
    granularity?: TrendGranularity;
  }) => {
    onFiltersChange?.({
      riskLevel: (next.riskLevel === undefined ? level : next.riskLevel) ?? undefined,
      sort: next.sort ?? sort,
      modules: next.modules ?? modules,
      periods: next.periods ?? periods,
      granularity: next.granularity ?? granularity,
    });
  };

  // 改筛选或排序后回到第一页，避免停在一个不再存在的页码上
  const changeLevel = (next: RiskLevel | null) => {
    setLevel(next);
    setPage(1);
    emitFilters({ riskLevel: next });
  };
  const changeSort = (next: RiskSort) => {
    setSort(next);
    setPage(1);
    emitFilters({ sort: next });
  };
  const changeModules = (next: string[]) => {
    setModules(next);
    setPage(1);
    emitFilters({ modules: next });
  };
  const changePeriods = (next: string[]) => {
    setPeriods(next);
    setPage(1);
    emitFilters({ periods: next });
  };
  /**
   * 切换时间粒度。
   *
   * 必须清空已选时间桶：`2026-05` 是月标识、`2026-W18` 是周标识，
   * 混在一起发给后端会直接 400。清空比「尽量保留」更诚实——
   * 用户能看出「粒度变了，时间筛选被重置」，而不是拿到一个空的列表发懵。
   */
  const changeGranularity = (next: TrendGranularity) => {
    if (next === granularity) return;
    setGranularity(next);
    setPeriods([]);
    setPage(1);
    emitFilters({ periods: [], granularity: next });
  };
  const changeRepository = (next: number) => {
    setRepositoryId(next);
    // 换仓库后旧页码没有意义，回到第一页
    setPage(1);
    onRepositoryChange(next);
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
      // 导出必须带上与列表完全相同的筛选：这是「导出 = 屏幕所见」的承诺。
      // 筛了某模块后仍导出全仓 600 条，用户会以为这 600 条都属于该模块。
      const result = await exportRiskList(repositoryId, {
        sort,
        risk_level: level ?? undefined,
        module: modules,
        period: periods,
        granularity,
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

  const notReady = error?.code === ERROR_CODES.PREDICTION_NOT_READY;
  const emptyKind = data
    ? emptyKindOf({ total: data.total, itemCount: data.items.length, filterLevel: level })
    : "none";

  const columns: ColumnsType<RiskPredictionItem> = [
    {
      title: "提交哈希",
      dataIndex: "commit_hash",
      width: 112,
      render: (hash: string) => <code className="commit-hash">{hash.slice(0, 7)}</code>,
    },
    {
      title: "作者",
      dataIndex: "author",
      width: 132,
      ellipsis: true,
      render: (author: string | null) => formatAuthor(author),
    },
    {
      title: "提交时间",
      dataIndex: "committed_at",
      width: 160,
      className: "time-cell",
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "缺陷概率",
      dataIndex: "risk_probability",
      width: 170,
      render: (value: number, record) => (
        <ProbabilityBar value={value} level={record.risk_level} />
      ),
    },
    {
      title: "风险等级",
      dataIndex: "risk_level",
      width: 96,
      render: (level_: RiskLevel) => <RiskLevelTag level={level_} />,
    },
    {
      title: "操作",
      key: "actions",
      width: 96,
      render: (_, record) => (
        <Button
          type="link"
          size="small"
          disabled={!onSelectCommit}
          onClick={(event) => {
            // 整行也可点击，这里阻止冒泡避免触发两次
            event.stopPropagation();
            onSelectCommit?.(record.commit_hash);
          }}
        >
          查看详情
        </Button>
      ),
    },
  ];

  return (
    <>
      <PageHeading
        eyebrow="审查队列"
        title="风险提交列表"
        description="按提交级别识别潜在缺陷，先处理高概率、改动集中的变更。"
        extra={
          data ? (
            <span className="model-badge">
              <span className="model-badge-dot" aria-hidden="true" />
              当前生效版本 #{data.model_run_id}
            </span>
          ) : undefined
        }
      />

      <div className="risk-layout">
        {/* 左侧筛选卡（Figma 画框 2 左栏） */}
        <Card
          title="筛选条件"
          className="risk-filter-card panel-card"
          size="small"
          extra={<span className="panel-kicker">LIVE</span>}
        >
          <div className="filter-stack">
            <div className="filter-block">
              <span className="filter-label">仓库</span>
              <Select
                value={repositoryId ?? undefined}
                placeholder="选择仓库"
                style={{ width: "100%" }}
                onChange={changeRepository}
                options={repositories.map((repo) => ({
                  value: repo.id,
                  label: repo.url.replace(/^https?:\/\/github\.com\//, ""),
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
              <span className="filter-label">风险等级</span>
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

            {/* 模块与时间筛选是趋势图下钻的「落地处」：从图表点进来时，
                被点的那个值直接在这里处于已选状态，用户能一眼看出在看什么，
                也能像调其它筛选一样继续增删 —— 而不是被锁死在下钻结果里。 */}
            <div className="filter-block">
              <span className="filter-label">
                模块
                {modules.length > 1 && <span className="filter-count">已选 {modules.length}</span>}
              </span>
              <Select
                mode="multiple"
                value={modules}
                placeholder={moduleOptions.length > 0 ? "全部模块" : "该仓库暂无模块数据"}
                style={{ width: "100%" }}
                disabled={moduleOptions.length === 0}
                onChange={changeModules}
                // 模块名可达 org.eclipse.jgit.lfs.server.test.ee8，不换行会撑破侧栏
                optionFilterProp="label"
                maxTagCount="responsive"
                allowClear
                options={moduleOptions.map((name) => ({ value: name, label: name }))}
              />
            </div>

            <div className="filter-block">
              <span className="filter-label">
                提交时间
                {periods.length > 1 && <span className="filter-count">已选 {periods.length}</span>}
              </span>
              <div className="period-control">
                <Select
                  mode="multiple"
                  value={periods}
                  placeholder={periodOptions.length > 0 ? "全部时段" : "该仓库暂无时段数据"}
                  style={{ width: "100%" }}
                  disabled={periodOptions.length === 0}
                  onChange={changePeriods}
                  maxTagCount="responsive"
                  allowClear
                  options={periodOptions.map((key) => ({ value: key, label: periodLabel(key) }))}
                />
                {/* 粒度与时间桶强绑定：月标识 2026-05 与周标识 2026-W18 不可混用，
                    所以放在同一块里，切换时清空已选（见 changeGranularity） */}
                <Select
                  value={granularity}
                  onChange={changeGranularity}
                  className="period-granularity"
                  options={[
                    { value: "month", label: "按月" },
                    { value: "week", label: "按周" },
                  ]}
                />
              </div>
            </div>

            <Button
              block
              className="soft-button"
              onClick={() => {
                changeLevel(null);
                changeSort(DEFAULT_RISK_SORT);
                changeModules([]);
                changePeriods([]);
              }}
            >
              重置全部筛选
            </Button>

            <p className="form-hint">
              阈值固定为：高风险 ≥70%，中风险 30%–70%，低风险 &lt;30%。
            </p>
          </div>
        </Card>

        {/* 右侧结果卡（Figma 画框 2 右栏） */}
        <Card
          title="提交列表"
          className="risk-result-card panel-card"
          extra={
            <div className="card-extra-row">
              {data && <span className="panel-kicker">共 {data.total} 条</span>}
              <Button
                type="text"
                size="small"
                className="inline-action"
                // 无数据时禁用：导出只有表头的空文件对用户没有意义
                disabled={loading || exporting || repositoryId === null || (data?.total ?? 0) === 0}
                title={
                  (data?.total ?? 0) === 0 ? "当前筛选条件下没有可导出的提交" : undefined
                }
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
          {repositoryId === null && (
            <StateHint
              kind="empty"
              message="还没有可分析的仓库。请先在「仓库管理」接入仓库并完成解析，再回来查看风险提交。"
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
                notReady ? undefined : (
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
                  <Button type="primary" onClick={() => setPage(1)}>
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
                dataSource={data.items}
                columns={columns}
                pagination={false}
                size="middle"
                // 与仓库表一致用 fixed：列宽声明了就按声明分配，
                // auto 会按内容猜，翻页后行内容变化会引起列宽跳动
                tableLayout="fixed"
                scroll={{ x: 766 }}
                onRow={(record) => ({
                  className: onSelectCommit ? "row-clickable" : undefined,
                  onClick: () => onSelectCommit?.(record.commit_hash),
                })}
              />
              <TablePagination
                page={page}
                size={size}
                total={data.total}
                onChangePage={setPage}
                onChangeSize={(next) => {
                  setSize(next);
                  setPage(1);
                }}
              />
            </>
          )}
        </Card>
      </div>
    </>
  );
}
