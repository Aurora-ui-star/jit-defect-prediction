import type EChartsReactCore from "echarts-for-react/lib/core";
import ReactEChartsCore from "echarts-for-react/lib/core";
import { useMemo, useRef } from "react";

import type { TrendPoint } from "../../api/types";
import { BRAND, RISK_COLOR, TEXT_MUTED } from "../../theme/tokens";
import { echarts } from "./echarts";
import { useAutoResize } from "./useAutoResize";

interface TrendChartsProps {
  points: TrendPoint[];
  /**
   * 点击某个时间桶时回调，参数是桶标识（`2026-05` / `2026-W18`）。
   *
   * 传**桶标识**而不是日期：时间范围的换算由后端统一做，
   * 前端各算一遍就会出现「图上说这月 30 条、点进去 28 条」。
   */
  onSelectPeriod?: (period: string) => void;
}

/** 图表高度。宽度一律交给容器实测，不写百分比。 */
const CHART_HEIGHT = 286;

/**
 * ECharts 的公共渲染参数。
 *
 * 只给 `height` 不给 `width`：`width: "100%"` 在图表挂载的瞬间容器还没完成布局，
 * echarts 会按 0 宽初始化，结果是**坐标轴画得出来但折线与柱条完全不渲染**。
 * 让 echarts 自己取容器的 clientWidth（配合外层容器撑满）比写死百分比可靠。
 *
 * `lazyUpdate` 让绘制推迟到下一帧，避开首次挂载的 0 尺寸测量。
 */
const CHART_STYLE = { height: CHART_HEIGHT };
const CHART_OPTS = { renderer: "canvas" as const, height: CHART_HEIGHT };

/** 把月份显示为 `5月`、ISO 周显示为 `W18`，减少横轴拥挤。 */
function shortPeriod(period: string): string {
  if (period.includes("-W")) {
    const week = period.split("-W")[1];
    return `W${week}`;
  }
  const month = Number(period.slice(5));
  return Number.isFinite(month) ? `${month}月` : period;
}

/** 折线图：各月缺陷引入比例。 */
export function DefectRateChart({ points, onSelectPeriod }: TrendChartsProps) {
  const chartRef = useRef<EChartsReactCore | null>(null);
  useAutoResize(chartRef);

  /**
   * Y 轴上限：按数据自适应，而不是写死 100%。
   *
   * 缺陷引入率的真实量级是个位数百分比 —— jgit 600 条提交里最高 3.45%。
   * 固定 `max: 1` 会把整条折线压在坐标轴底部，图上只剩一条贴底的线，
   * 读者会以为「没有数据」，实际是刻度选错了。
   *
   * 上下两个边界：
   * - 下限 5%：全 0 的窗口也有刻度可读，不退化成一条直线
   * - 上限 100%：真出现高比例时折线不会被顶出画布
   */
  const rateCeiling = useMemo(() => {
    const peak = points.reduce((max, point) => Math.max(max, point.defect_rate ?? 0), 0);
    // 留 15% 顶部余量，否则峰值点的圆点会正好压在顶边线上被切掉一半
    return Math.max(0.05, Math.min(1, peak * 1.15));
  }, [points]);

  const option = useMemo(
    () => ({
      grid: { left: 48, right: 24, top: 24, bottom: 32 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "rgba(13, 22, 40, 0.92)",
        borderWidth: 0,
        textStyle: { color: "#ffffff", fontSize: 12 },
        valueFormatter: (value: number) => `${(value * 100).toFixed(1)}%`,
      },
      aria: {
        enabled: true,
        description: "缺陷引入比例趋势图",
        decal: { show: false },
      },
      xAxis: {
        type: "category",
        data: points.map((point) => shortPeriod(point.period)),
        axisLine: { lineStyle: { color: "rgba(148, 163, 184, 0.28)" } },
        axisTick: { show: false },
        axisLabel: { color: TEXT_MUTED, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        max: rateCeiling,
        min: 0,
        splitNumber: 4,
        axisLabel: {
          color: TEXT_MUTED,
          fontSize: 11,
          // 上限很小时保留一位小数，否则 1% 与 2% 之间无法区分
          formatter: (value: number) =>
            rateCeiling <= 0.1 ? `${(value * 100).toFixed(1)}%` : `${Math.round(value * 100)}%`,
        },
        splitLine: {
          lineStyle: { color: "rgba(148, 163, 184, 0.14)", type: "dashed" },
        },
      },
      series: [
        {
          name: "缺陷引入比例",
          type: "line",
          // 不用平滑曲线：数据是每个月的离散比例，平滑会把「0 → 3% → 0」
          // 画成连续波浪，看起来像中间月份也有非零值
          smooth: false,
          symbol: "circle",
          symbolSize: 7,
          // 保留符号：否则「值为 0 的月份」与「没有数据的月份」在图上完全一样
          showSymbol: true,
          data: points.map((point) => point.defect_rate),
          itemStyle: { color: RISK_COLOR.HIGH, borderWidth: 2, borderColor: "#fff" },
          lineStyle: { width: 3, color: RISK_COLOR.HIGH },
          areaStyle: { color: "rgba(217, 45, 32, 0.09)" },
          emphasis: { focus: "series", scale: 1.2 },
        },
      ],
    }),
    [points, rateCeiling],
  );

  /**
   * 点击某个时间桶 → 交给上层下钻。
   *
   * 用 `dataIndex` 反查原始桶标识，而不是用 `params.name`：
   * 横轴显示的是缩写（`5月` / `W18`），拿它反推年份是不可能的。
   */
  const handleClick = (params: { dataIndex?: number }) => {
    if (!onSelectPeriod || params.dataIndex === undefined) return;
    const point = points[params.dataIndex];
    if (point) onSelectPeriod(point.period);
  };

  return (
    <ReactEChartsCore
      ref={chartRef}
      echarts={echarts}
      option={option}
      style={CHART_STYLE}
      opts={CHART_OPTS}
      lazyUpdate
      notMerge
      onEvents={onSelectPeriod ? { click: handleClick } : undefined}
    />
  );
}

/** 柱状图：各月提交总数。 */
export function CommitVolumeChart({ points, onSelectPeriod }: TrendChartsProps) {
  const chartRef = useRef<EChartsReactCore | null>(null);
  useAutoResize(chartRef);

  const option = useMemo(
    () => ({
      grid: { left: 48, right: 24, top: 34, bottom: 32 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "rgba(13, 22, 40, 0.92)",
        borderWidth: 0,
        textStyle: { color: "#ffffff", fontSize: 12 },
      },
      aria: {
        enabled: true,
        description: "各时间桶提交数量图",
        decal: { show: false },
      },
      xAxis: {
        type: "category",
        data: points.map((point) => shortPeriod(point.period)),
        axisLine: { lineStyle: { color: "rgba(148, 163, 184, 0.28)" } },
        axisTick: { show: false },
        axisLabel: { color: TEXT_MUTED, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: TEXT_MUTED, fontSize: 11 },
        splitLine: {
          lineStyle: { color: "rgba(148, 163, 184, 0.14)", type: "dashed" },
        },
      },
      series: [
        {
          name: "提交数",
          type: "bar",
          barMaxWidth: 30,
          data: points.map((point) => point.commits),
          itemStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "#5e8bff" },
              { offset: 1, color: BRAND },
            ]),
            borderRadius: [7, 7, 3, 3],
          },
          emphasis: { itemStyle: { color: "#1e47d8" } },
          // 提交量月度差异很大（例如某月 43、邻月 1），仅靠高度无法读出具体值，
          // 直接标在柱顶；0 不标，避免一排「0」显得杂乱
          label: {
            show: true,
            position: "top",
            color: TEXT_MUTED,
            fontSize: 11,
            formatter: ({ value }: { value: number }) => (value > 0 ? String(value) : ""),
          },
        },
      ],
    }),
    [points],
  );

  const handleClick = (params: { dataIndex?: number }) => {
    if (!onSelectPeriod || params.dataIndex === undefined) return;
    const point = points[params.dataIndex];
    if (point) onSelectPeriod(point.period);
  };

  return (
    <ReactEChartsCore
      ref={chartRef}
      echarts={echarts}
      option={option}
      style={CHART_STYLE}
      opts={CHART_OPTS}
      lazyUpdate
      notMerge
      onEvents={onSelectPeriod ? { click: handleClick } : undefined}
    />
  );
}
