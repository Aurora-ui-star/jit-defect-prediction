import type { PageKey } from "./AppLayout";

/**
 * 页面标识 → 页面名称。
 *
 * 侧栏导航、顶栏面包屑与浏览器标题共用这一份，避免三处各写一份而口径漂移。
 * 单独成文件而非放在 `AppLayout.tsx` 里：后者要保持「只导出组件」，
 * 否则 react-refresh 会因混合导出而失效（页面热更新变成整页刷新）。
 */
export const PAGE_LABELS: Record<PageKey, string> = {
  repositories: "仓库管理",
  risks: "风险提交",
  detail: "提交详情",
  dashboard: "趋势概览",
  datasets: "数据集",
  training: "模型训练",
  evaluation: "模型评估",
  models: "模型管理",
  predict: "预测",
  gridcheck: "九宫格自检",
  debug: "调试台",
};
