import type EChartsReactCore from "echarts-for-react/lib/core";
import ReactEChartsCore from "echarts-for-react/lib/core";
import { useMemo, useRef } from "react";

import type { ModuleRiskItem } from "../../api/types";
import { formatShare } from "../../utils/moduleRisk";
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
 * - **红灰双层而非单色柱**：整根条是提交总数，红色那一段就是有缺陷的提交。
 *   早先的做法是「条长表示提交数、颜色按占比跳三档」，问题是那三档颜色
 *   （深红 / 暗琥珀 / 深绿）明度几乎一样，18px 宽的条上根本分不出来，
 *   而且没有图例，颜色代表什么全靠猜。改成两层之后颜色只剩两种、
 *   一种一个意思，占比还能直接从红段的长度读出来，比三档色阶准确。
 * - **颜色只用于「有没有缺陷」**：红色留给有缺陷，其余用中性灰。
 *   不用红绿配对是因为红绿色盲看不出差别，而红与灰在明度上差得远。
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
      // 顶部留出图例的高度，否则图例会压在第一批柱子上
      grid: { left: 12, right: 96, top: 34, bottom: 24, containLabel: true },
      legend: {
        top: 0,
        right: 0,
        icon: "roundRect",
        itemWidth: 10,
        itemHeight: 10,
        itemGap: 14,
        textStyle: { color: theme.muted, fontSize: 11 },
        // 显式给 data：不写的话第三个（承载标签的散点）也会被收进图例
        data: ["有缺陷", "无缺陷"],
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: "rgba(27, 35, 43, 0.94)",
        borderWidth: 0,
        textStyle: { color: "#ffffff", fontSize: 12 },
        formatter: (params: { dataIndex: number }[]) => {
          const first = params[0];
          const item = first ? ordered[first.dataIndex] : undefined;
          if (!item) return "";
          return [
            `<b>${item.module}</b>`,
            `提交 ${item.commits} 条`,
            `有缺陷 ${item.high_risk_commits} 条（${formatShare(item.high_risk_share)}）`,
            `无缺陷 ${item.commits - item.high_risk_commits} 条`,
          ].join("<br/>");
        },
      },
      aria: {
        enabled: true,
        description: "各模块提交数与该模块有缺陷占比的条形图，红色段为有缺陷的提交",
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
          // 底层画整根条（提交总数，浅灰），上层再把有缺陷那一段用红色盖上去。
          // 用 overlay 而不是 stack：stack 的场合标签只能挂在某一段上，
          // 某模块全部有缺陷时「无缺陷」那截长度为 0，条尾数字就跟着消失，
          // 而那恰恰是最该看清的一条。overlay 下总长度在底层，标签永远有位置。
          name: "无缺陷",
          type: "bar",
          barMaxWidth: 18,
          // 用 surface-variant 而不是更浅的容器色：对比卡片底色要能看出「这里有一根条」，
          // 图例里的小方块也跟着这个色走，太浅会让人以为图例少了一项
          itemStyle: { color: theme.grid, borderRadius: [0, 4, 4, 0] },
          data: ordered.map((item) => item.commits),
          // 两条 series 都从 0 起，红段自然落在灰段左侧，视觉上仍是「一段红 + 一段灰」
          z: 1,
          label: {
            show: true,
            position: "right",
            distance: 8,
            color: theme.muted,
            fontSize: 11,
            formatter: (params: { dataIndex: number }) => {
              const item = ordered[params.dataIndex];
              if (!item) return "";
              return `${item.commits} 条 · ${formatShare(item.high_risk_share)}`;
            },
          },
        },
        {
          name: "有缺陷",
          type: "bar",
          barMaxWidth: 18,
          itemStyle: { color: theme.high, borderRadius: [4, 0, 0, 4] },
          data: ordered.map((item) => item.high_risk_commits),
          // 后声明的盖在上面，红段才会显出来
          z: 2,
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
