import type EChartsReactCore from "echarts-for-react/lib/core";
import ReactEChartsCore from "echarts-for-react/lib/core";
import { useMemo, useRef } from "react";

import type { ModuleRiskItem } from "../../api/types";
import { TEXT_MUTED } from "../../theme/tokens";
import { formatShare, riskColor } from "../../utils/moduleRisk";
import { echarts } from "./echarts";
import { useAutoResize } from "./useAutoResize";

interface ModuleDistributionChartProps {
  modules: ModuleRiskItem[];
  /**
   * 点击某个模块的条形时回调，参数是**完整模块名**（不是剥过前缀的显示名）。
   *
   * 必须传完整名：显示名只用于减少视觉噪音，拿去筛选会筛不到东西
   * （`ssh.apache` 在后端不是任何提交的模块名，`org.eclipse.jgit.ssh.apache` 才是）。
   */
  onSelectModule?: (module: string) => void;
}

/**
 * 图表高度随模块数增长：横向条形图每个模块占一行，固定高度会把 10 个模块
 * 压成几条线。设下限避免只有 1~2 个模块时图看起来空空荡荡。
 */
function chartHeight(count: number): number {
  return Math.min(Math.max(count * 34 + 76, 200), 520);
}


/** 只由字母/数字/下划线组成的段，才当作 Java 包的组成部分。 */
const PACKAGE_SEGMENT = /^[A-Za-z_][A-Za-z0-9_]*$/;

/** 形如 `org.eclipse.jgit.ssh.apache` 的三段及以上标识符，视作 Java 包名。 */
function isPackageName(module: string): boolean {
  const segments = module.split(".");
  return segments.length >= 3 && segments.every((segment) => PACKAGE_SEGMENT.test(segment));
}

/**
 * 求所有 Java 包名共有的前缀段（如 `org.eclipse.jgit`）。
 *
 * 只统计形似包名的模块：真实数据里混着 `Documentation`、`lib`、`.github`、
 * `(root)` 这类非包模块，把它们算进来会让公共前缀直接退化为空。
 *
 * **为什么需要它**：Java 项目的模块是全限定包名，`org.eclipse.jgit.` 这段
 * 在 38 个模块里重复 38 次，不携带任何区分信息。原先截断到 120px 后，
 * 三个不同的 `org.eclipse.jgit.*` 模块会显示成完全相同的
 * `org.eclipse.jgit.pa...`，读者无法判断条对应哪个模块。
 */
function commonPackagePrefix(modules: string[]): string[] {
  const packages = modules.filter(isPackageName).map((module) => module.split("."));
  if (packages.length === 0) return [];

  const prefix: string[] = [];
  const depth = Math.min(...packages.map((segments) => segments.length));
  for (let i = 0; i < depth; i += 1) {
    const unique = new Set(packages.map((segments) => segments[i]));
    if (unique.size > 1) break;
    prefix.push(packages[0][i]);
  }
  return prefix;
}

/**
 * 模块名的显示形式：去掉共有的包前缀，只留有区分度的部分。
 *
 * 实测 jgit 的 38 个模块：剥掉 `org.eclipse.jgit` 后最长 19 字符、
 * **零重名**（`ssh.apache` / `lfs.server.test.ee8` / `http.server.ee8`
 * 都能唯一识别）。完整名仍保留在 tooltip 里。
 */
function shortModuleName(module: string, prefix: string[]): string {
  if (!isPackageName(module) || prefix.length === 0) return module;
  const rest = module.split(".").slice(prefix.length);
  return rest.length > 0 ? rest.join(".") : "(顶层)";
}

/**
 * 按模块的风险分布（任务 8.7）。
 *
 * 设计取舍：
 *
 * - **横向条形图**而非饼图：模块名长短不一（`core`、`(root)`、`chapter-12`），
 *   横轴放名字才读得清；饼图放 8 个以上模块就没法看了。
 * - **按提交数排序**（后端已排好，这里不重排）：先看哪个模块最活跃；
 *   高风险占比用颜色深浅表达，不占用长度轴。长度表示规模、颜色表示风险，
 *   两个维度分开编码，比「长度同时表示两种含义」易懂。
 * - 数值标签放在条尾，标「N 条 / 占比」——只看颜色无法判断是 2 条里的 2 条
 *   还是 200 条里的 2 条。
 */
export function ModuleDistributionChart({ modules, onSelectModule }: ModuleDistributionChartProps) {
  const chartRef = useRef<EChartsReactCore | null>(null);
  useAutoResize(chartRef);

  // ECharts 的类目轴自下而上绘制，反转后与列表的「最活跃在最上」一致
  const ordered = useMemo(() => [...modules].reverse(), [modules]);
  const height = chartHeight(modules.length);

  // 公共包前缀按当前数据算，不硬编码：换一个仓库时它可能是
  // `org.apache.lucene` 或 `com.example`，硬编码必然失效
  const prefix = useMemo(
    () => commonPackagePrefix(modules.map((item) => item.module)),
    [modules],
  );

  const option = useMemo(
    () => ({
      grid: { left: 12, right: 96, top: 12, bottom: 24, containLabel: true },
      tooltip: {
        trigger: "item",
        backgroundColor: "rgba(13, 22, 40, 0.92)",
        borderWidth: 0,
        textStyle: { color: "#ffffff", fontSize: 12 },
        formatter: (params: { name: string; dataIndex: number }) => {
          const item = ordered[params.dataIndex];
          if (!item) return "";
          return [
            `<b>${item.module}</b>`,
            `提交 ${item.commits} 条`,
            `高风险 ${item.high_risk_commits} 条（${formatShare(item.high_risk_share)}）`,
          ].join("<br/>");
        },
      },
      aria: {
        enabled: true,
        description: "各模块提交数与该模块高风险占比的横向条形图",
        decal: { show: false },
      },
      xAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: TEXT_MUTED, fontSize: 11 },
        splitLine: {
          lineStyle: { color: "rgba(148, 163, 184, 0.14)", type: "dashed" },
        },
      },
      yAxis: {
        type: "category",
        data: ordered.map((item) => item.module),
        axisLine: { lineStyle: { color: "rgba(148, 163, 184, 0.28)" } },
        axisTick: { show: false },
        axisLabel: {
          color: TEXT_MUTED,
          fontSize: 11,
          // 剥掉公共包前缀后再显示；完整名在 tooltip 里，需要确认时悬停
          formatter: (value: string) => shortModuleName(value, prefix),
          // 兜底截断：万一某仓库的包名层级格外深，仍不会把绘图区挤没
          width: 132,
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
            // 颜色按该模块的高风险占比取，用风险色系而非品牌色：
            // 这一列的语义是「风险有多集中」，与趋势图的「量」不同
            itemStyle: { color: riskColor(item.high_risk_share) },
          })),
          itemStyle: { borderRadius: [0, 6, 6, 0] },
          label: {
            show: true,
            position: "right",
            color: TEXT_MUTED,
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
    [ordered, prefix],
  );

  /**
   * 点击条形 → 下钻到该模块的风险提交。
   *
   * `ordered` 是**反转后**的数组（ECharts 类目轴自下而上绘制），
   * 所以 `dataIndex` 要映射回 `ordered`，不能直接用 `modules` 的下标——
   * 用错会「点第二个模块、跳去倒数第二个」。
   */
  const handleClick = (params: { dataIndex?: number }) => {
    if (!onSelectModule || params.dataIndex === undefined) return;
    const item = ordered[params.dataIndex];
    if (item) onSelectModule(item.module);
  };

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
      onEvents={onSelectModule ? { click: handleClick } : undefined}
    />
  );
}
