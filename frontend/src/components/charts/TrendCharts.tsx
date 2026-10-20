import ReactEChartsCore from "echarts-for-react/lib/core";
import { useMemo } from "react";

import type { TrendPoint } from "../../api/types";
import { BRAND, RISK_COLOR } from "../../theme/tokens";
import { echarts } from "./echarts";

interface TrendChartsProps {
  points: TrendPoint[];
}

/**
 * ECharts 的公共渲染参数。
 *
 * `lazyUpdate` + 显式 `notMerge`：图表随页面首次挂载时容器可能尚未完成布局，
 * 立即同步初始化会按 0 宽高测量，导致柱状图完全不渲染、折线贴底。
 * 延迟到下一帧绘制并用 `opts.height/width` 兜底，可稳定显示。
 */
const CHART_STYLE = { height: 260, width: "100%" };
const CHART_OPTS = { renderer: "canvas" as const, height: 260 };

/** 把 2026-05 显示为 5月，减少横轴拥挤。 */
function shortPeriod(period: string): string {
  const month = Number(period.slice(5));
  return Number.isFinite(month) ? `${month}月` : period;
}

/** 折线图：各月缺陷引入比例。 */
export function DefectRateChart({ points }: TrendChartsProps) {
  const option = useMemo(
    () => ({
      grid: { left: 48, right: 24, top: 24, bottom: 32 },
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: number) => `${(value * 100).toFixed(1)}%`,
      },
      xAxis: {
        type: "category",
        data: points.map((point) => shortPeriod(point.period)),
        axisLine: { lineStyle: { color: "#e5e6eb" } },
        axisLabel: { color: "#8c8c8c" },
      },
      yAxis: {
        type: "value",
        max: 1,
        axisLabel: { color: "#8c8c8c", formatter: (value: number) => `${value * 100}%` },
        splitLine: { lineStyle: { color: "#f2f3f5" } },
      },
      series: [
        {
          name: "缺陷引入比例",
          type: "line",
          smooth: true,
          symbolSize: 6,
          data: points.map((point) => point.defect_rate),
          itemStyle: { color: RISK_COLOR.HIGH },
          lineStyle: { width: 2, color: RISK_COLOR.HIGH },
          areaStyle: { color: "rgba(245,34,45,0.08)" },
        },
      ],
    }),
    [points],
  );

  return (
    <ReactEChartsCore
      echarts={echarts}
      option={option}
      style={CHART_STYLE}
      opts={CHART_OPTS}
      lazyUpdate
      notMerge
    />
  );
}

/** 柱状图：各月提交总数。 */
export function CommitVolumeChart({ points }: TrendChartsProps) {
  const option = useMemo(
    () => ({
      grid: { left: 48, right: 24, top: 24, bottom: 32 },
      tooltip: { trigger: "axis" },
      xAxis: {
        type: "category",
        data: points.map((point) => shortPeriod(point.period)),
        axisLine: { lineStyle: { color: "#e5e6eb" } },
        axisLabel: { color: "#8c8c8c" },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: "#8c8c8c" },
        splitLine: { lineStyle: { color: "#f2f3f5" } },
      },
      series: [
        {
          name: "提交数",
          type: "bar",
          barMaxWidth: 28,
          data: points.map((point) => point.commits),
          itemStyle: { color: BRAND, borderRadius: [3, 3, 0, 0] },
        },
      ],
    }),
    [points],
  );

  return (
    <ReactEChartsCore
      echarts={echarts}
      option={option}
      style={CHART_STYLE}
      opts={CHART_OPTS}
      lazyUpdate
      notMerge
    />
  );
}
