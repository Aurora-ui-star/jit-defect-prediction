import type EChartsReactCore from "echarts-for-react/lib/core";
import ReactEChartsCore from "echarts-for-react/lib/core";
import { useMemo, useRef } from "react";

import type { ModuleRiskItem } from "../../api/types";
import { formatShare, riskColor } from "../../utils/moduleRisk";
import { useChartTheme } from "./chartTheme";
import { echarts } from "./echarts";
import { useAutoResize } from "./useAutoResize";

interface ModuleDistributionChartProps {
  modules: ModuleRiskItem[];
}

/**
 * 图表高度随模块数增长：横向条形图每个模块占一行，固定高度会把 10 个模块
 * 压成几条线。设下限避免只有 1~2 个模块时图看起来空空荡荡。
 */
function chartHeight(count: number): number {
  return Math.min(Math.max(count * 32 + 80, 220), 900);
}

/**
 * 按模块的风险分布（任务 8.7）。
 *
 * 设计取舍：
 *
 * - **横向条形图**而非饼图：模块名长短不一（`core`、`(root)`、`chapter-12`），
 *   横轴放名字才读得清；饼图放 8 个以上模块就没法看了。
 * - **按提交数排序**（后端已排好，这里不重排）：先看哪个模块最活跃；
 *   有缺陷占比用颜色深浅表达，不占用长度轴。长度表示规模、颜色表示结论，
 *   两个维度分开编码，比「长度同时表示两种含义」易懂。
 * - 数值标签放在条尾，标「N 条 / 占比」——只看颜色无法判断是 2 条里的 2 条
 *   还是 200 条里的 2 条。
 */
export function ModuleDistributionChart({ modules }: ModuleDistributionChartProps) {
  const chartRef = useRef<EChartsReactCore | null>(null);
  const theme = useChartTheme();
  useAutoResize(chartRef);

  // ECharts 的类目轴自下而上绘制，反转后与列表的「最活跃在最上」一致
  const ordered = useMemo(() => [...modules].reverse(), [modules]);
  const height = chartHeight(modules.length);

  const option = useMemo(
    () => ({
      grid: { left: 12, right: 96, top: 12, bottom: 24, containLabel: true },
      tooltip: {
        trigger: "item",
        backgroundColor: "rgba(27, 35, 43, 0.94)",
        borderWidth: 0,
        textStyle: { color: "#ffffff", fontSize: 12 },
        formatter: (params: { name: string; dataIndex: number }) => {
          const item = ordered[params.dataIndex];
          if (!item) return "";
          return [
            `<b>${item.module}</b>`,
            `提交 ${item.commits} 条`,
            `有缺陷 ${item.high_risk_commits} 条（${formatShare(item.high_risk_share)}）`,
          ].join("<br/>");
        },
      },
      aria: {
        enabled: true,
        description: "各模块提交数与该模块有缺陷占比的横向条形图",
        decal: { show: false },
      },
      xAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: theme.muted, fontSize: 11 },
        splitLine: {
          lineStyle: { color: theme.grid, type: "dashed" },
        },
      },
      yAxis: {
        type: "category",
        data: ordered.map((item) => item.module),
        axisLine: { lineStyle: { color: theme.grid } },
        axisTick: { show: false },
        axisLabel: {
          color: theme.muted,
          fontSize: 11,
          // 模块名过长时截断，避免把绘图区挤没
          width: 120,
          overflow: "truncate",
        },
      },
      series: [
        {
          name: "提交数",
          type: "bar",
          barMaxWidth: 18,
          data: ordered.map((item) => ({
            value: item.commits,
            // 颜色按该模块的有缺陷占比取，用风险色系而非品牌色：
            // 这一列的语义是「风险有多集中」，与趋势图的「量」不同
            itemStyle: { color: riskColor(item.high_risk_share) },
          })),
          itemStyle: { borderRadius: [0, 6, 6, 0] },
          label: {
            show: true,
            position: "right",
            color: theme.muted,
            fontSize: 11,
            formatter: (params: { dataIndex: number }) => {
              const item = ordered[params.dataIndex];
              if (!item) return "";
              return `${item.commits} 条 · ${formatShare(item.high_risk_share)}`;
            },
          },
        },
      ],
    }),
    [ordered, theme],
  );

  return (
    <ReactEChartsCore
      echarts={echarts}
      ref={chartRef}
      option={option}
      // 只给 height：给 width:"100%" 会让 echarts 在挂载瞬间按 0 宽初始化，
      // 表现为坐标轴画得出来但柱条完全不渲染（详见 useAutoResize 的注释）
      style={{ height }}
      opts={{ renderer: "canvas", height }}
      notMerge
      lazyUpdate
    />
  );
}
