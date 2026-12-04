import type EChartsReactCore from "echarts-for-react/lib/core";
import ReactEChartsCore from "echarts-for-react/lib/core";
import { useMemo, useRef } from "react";

import type { ModuleRiskItem } from "../../api/types";
import { formatShare, RISK_BANDS, riskBandOf } from "../../utils/moduleRisk";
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
 * - **红灰双层 + 分档色阶**：整根条是提交总数，红色那一段就是有缺陷的提交；
 *   红段的颜色再按占比分四档，这样同一列里 12% 和 48% 不会长得一模一样。
 *   早先的做法是「条长表示提交数、颜色按占比跳三档」，问题是那三档是
 *   （深红 / 暗琥珀 / 深绿）三种不同色相、明度却几乎一样，18px 宽的条上
 *   分不出来，也没有图例；现在改成同一色相由浅到深，靠明度分档，
 *   颜色顺序本身就是风险顺序，不用先学会规则。
 * - **颜色只用红系与中性灰**：不用红绿配对是因为红绿色盲看不出差别。
 * - 数值标签放在条尾，标「N 条 / 占比」——只看颜色无法判断是 2 条里的 2 条
 *   还是 200 条里的 2 条。
 * - 图例画在图表上方的 DOM 里，不放进 canvas：分档要标区间（10–25%），
 *   而 ECharts 图例只能显示系列名。
 */
export function ModuleDistributionChart({ modules }: ModuleDistributionChartProps) {
  const chartRef = useRef<EChartsReactCore | null>(null);
  const theme = useChartTheme();
  useAutoResize(chartRef);

  // ECharts 的类目轴自下而上绘制，反转后与列表的「最活跃在最上」一致
  const ordered = useMemo(() => [...modules].reverse(), [modules]);
  const height = chartHeight(modules.length);

  /** 本次数据实际用到的档位；图例只列这些，免得摆一堆永远碰不到的档 */
  const usedBands = useMemo(() => {
    const keys = new Set(modules.filter((item) => item.high_risk_commits > 0).map(
      (item) => riskBandOf(item.high_risk_share).key,
    ));
    return RISK_BANDS.filter((band) => band.key === "none" || keys.has(band.key));
  }, [modules]);

  const option = useMemo(
    () => ({
      grid: { left: 12, right: 96, top: 12, bottom: 8, containLabel: true },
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
          const band = riskBandOf(item.high_risk_share);
          return [
            `<b>${item.module}</b>`,
            `提交 ${item.commits} 条`,
            `有缺陷 ${item.high_risk_commits} 条（${formatShare(item.high_risk_share)}）`,
            `无缺陷 ${item.commits - item.high_risk_commits} 条`,
            `风险档：${band.label}（${band.range}）`,
          ].join("<br/>");
        },
      },
      aria: {
        enabled: true,
        description:
          "各模块提交数与该模块有缺陷占比的条形图，整根条为提交总数，" +
          "其中深色段为有缺陷的提交，颜色越深表示占比越高",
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
          // 逐条按占比取档：同一张图里不同模块的严重程度才分得开。
          // 空白模块（0 条有缺陷）也要给颜色，否则 ECharts 会用默认色画一段
          // 长度为 0 的柱子，图例和提示里出现一个不属于任何档的颜色。
          data: ordered.map((item) => ({
            value: item.high_risk_commits,
            itemStyle: {
              color: riskBandOf(item.high_risk_share).color,
              borderRadius: [4, 0, 0, 4],
            },
          })),
          itemStyle: { borderRadius: [4, 0, 0, 4] },
          // 后声明的盖在上面，红段才会显出来
          z: 2,
        },
      ],
    }),
    [ordered, theme],
  );

  return (
    <>
      {/* 图例用 DOM 画而不是 ECharts 自带的：分档要带区间文字（10–25%），
          而 ECharts 的图例只能显示系列名，写不进区间；
          再者它画在 canvas 里，字号与页面其余文字对不齐。

          注意这里不能用一层 flex 容器把图表也包进去：echarts 在挂载瞬间
          靠父元素的宽度初始化，多包一层 flex 会让它先测到 0 宽，
          表现为坐标轴画得出来但柱条不渲染。图例与图表保持兄弟关系。 */}
      <ul className="module-dist-legend" aria-label="风险档位图例">
        {/* 条长与条尾数字的说明也收进这一行：原来图上和图下各有一套图例，
            上面标颜色分档、下面标条长含义，读的人要来回对两次。 */}
        <li className="module-dist-legend-note">条长 = 提交总数</li>
        {usedBands.map((band) => (
          <li key={band.key}>
            <span
              className="module-dist-swatch"
              style={{ background: band.color }}
              aria-hidden="true"
            />
            <span className="module-dist-legend-label">{band.label}</span>
            <span className="module-dist-legend-range">{band.range}</span>
          </li>
        ))}
      </ul>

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
    </>
  );
}
