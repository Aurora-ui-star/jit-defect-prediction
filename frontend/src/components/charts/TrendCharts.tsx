import type EChartsReactCore from "echarts-for-react/lib/core";
import ReactEChartsCore from "echarts-for-react/lib/core";
import { useEffect, useMemo, useRef } from "react";

import type { TrendPoint } from "../../api/types";
import { BRAND, RISK_COLOR, TEXT_MUTED } from "../../theme/tokens";
import { echarts } from "./echarts";

interface TrendChartsProps {
  points: TrendPoint[];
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

/**
 * 容器尺寸变化时让 echarts 重新测量。
 *
 * 单靠 `lazyUpdate` 并不够——它只推迟一帧，若此时容器宽度仍为 0 或仍是旧值
 * （全宽布局 + Web 字体加载都会让卡片在挂载后才确定最终宽度），
 * 图表就会保留第一次测到的错误尺寸：坐标轴按旧宽度画，数据图形不出现或错位。
 * 用 ResizeObserver 监听真实尺寸，变一次就 resize 一次，才是可靠的收口。
 */
function useAutoResize(ref: React.RefObject<EChartsReactCore | null>) {
  useEffect(() => {
    const instance = ref.current?.getEchartsInstance();
    if (!instance) return;
    const container = instance.getDom();
    if (!container) return;

    // 首次挂载后再补一次，覆盖「布局已完成但 echarts 先测了」的情形
    const raf = requestAnimationFrame(() => instance.resize());
    if (typeof ResizeObserver === "undefined") {
      return () => cancelAnimationFrame(raf);
    }

    let lastWidth = container.clientWidth;
    const observer = new ResizeObserver(() => {
      const width = container.clientWidth;
      // 宽度没变就不必重绘，避免与动画叠加造成闪烁
      if (width === lastWidth || width === 0) return;
      lastWidth = width;
      instance.resize();
    });
    observer.observe(container);

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, [ref]);
}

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
export function DefectRateChart({ points }: TrendChartsProps) {
  const chartRef = useRef<EChartsReactCore | null>(null);
  useAutoResize(chartRef);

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
        max: 1,
        axisLabel: {
          color: TEXT_MUTED,
          fontSize: 11,
          formatter: (value: number) => `${value * 100}%`,
        },
        splitLine: {
          lineStyle: { color: "rgba(148, 163, 184, 0.14)", type: "dashed" },
        },
      },
      series: [
        {
          name: "缺陷引入比例",
          type: "line",
          smooth: true,
          symbol: "circle",
          symbolSize: 7,
          showSymbol: false,
          data: points.map((point) => point.defect_rate),
          itemStyle: { color: RISK_COLOR.HIGH, borderWidth: 2, borderColor: "#fff" },
          lineStyle: { width: 3, color: RISK_COLOR.HIGH },
          areaStyle: { color: "rgba(217, 45, 32, 0.09)" },
          emphasis: { focus: "series", scale: 1.2 },
        },
      ],
    }),
    [points],
  );

  return (
    <ReactEChartsCore
      ref={chartRef}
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

  return (
    <ReactEChartsCore
      ref={chartRef}
      echarts={echarts}
      option={option}
      style={CHART_STYLE}
      opts={CHART_OPTS}
      lazyUpdate
      notMerge
    />
  );
}
