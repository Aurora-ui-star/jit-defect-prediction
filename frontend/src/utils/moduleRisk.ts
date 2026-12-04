/**
 * 按模块风险分布的展示规则（纯函数，与 React 无关）。
 *
 * 单独成文件而非放在图表组件里：组件文件只导出组件，
 * 否则 `react-refresh/only-export-components` 会警告热更新失效。
 */

/**
 * 把 `high_risk_share`（0~1）格式化为百分比。
 *
 * 保留一位小数但去掉多余的 `.0`：`100%` 比 `100.0%` 读起来干净，
 * 而 `33.3%` 又需要那位小数。
 */
export function formatShare(share: number): string {
  if (!Number.isFinite(share)) return "0%";
  const pct = Math.round(share * 1000) / 10;
  return `${Number.isInteger(pct) ? pct : pct.toFixed(1)}%`;
}

/**
 * 有缺陷占比的分档。
 *
 * 从「红 / 灰两色」改成五档顺序色阶，是为了让「风险有多集中」有个中间层次：
 * 两色只能回答「有没有问题」，而 12% 和 48% 在图上长得一模一样，
 * 都是同一块红。分档之后这一列自身就能排序。
 *
 * 上界划在 75% 而不是 100%：JIT 数据里大模块的占比集中在高位
 * （jgit 的 38 个模块里有 25 个 ≥50%），只用「≥50%」一档会让大半张图
 * 是同一个颜色，分档等于没分。50–75% 与 ≥75% 拆开之后，
 * 「一半问题」和「几乎全有问题」才分得开。
 *
 * 色阶是**同一色相由浅到深**，不是红黄绿三色。原因：
 * - 红绿配对对红绿色盲无效，而深浅单色阶靠明度区分，谁都能读
 * - 深浅天然有顺序，读者不用记「哪个颜色更严重」；三种不同色相则要先学会规则
 *
 * 明度差每档约 12（L*），在 18px 高的条上仍能分辨；最低档不用更浅的色，
 * 否则在浅色卡片底上几乎看不见——这正是「看不出颜色区别」的原问题。
 * 最重一档与全局风险标签同为深红，图表和表格里的「高风险」才是同一种红。
 */
export interface RiskBand {
  key: "none" | "low" | "medium" | "high" | "severe" | "critical";
  /** 图例上的短标签 */
  label: string;
  /** 图例上显示的区间；最高档不带右界 */
  range: string;
  /** 下界，含 */
  min: number;
  /** 上界，不含；最高档用 Infinity */
  max: number;
  color: string;
}

export const RISK_BANDS: RiskBand[] = [
  {
    key: "none",
    label: "无缺陷",
    range: "0%",
    min: 0,
    max: 0,
    // 这一档只用于图例与整根底条，占比为 0 时根本不画红段。
    // 必须写具体的十六进制值而不是 var(--divider)：ECharts 用 canvas 绘制，
    // 识别不了 CSS 变量，一个解析不了的颜色会让整个系列静默画不出来。
    color: "#d5d2c9",
  },
  {
    key: "low",
    label: "低",
    range: "0–10%",
    min: 0,
    max: 0.1,
    color: "#f9c99b",
  },
  {
    key: "medium",
    label: "中",
    range: "10–25%",
    min: 0.1,
    max: 0.25,
    color: "#f5985b",
  },
  {
    key: "high",
    label: "高",
    range: "25–50%",
    min: 0.25,
    max: 0.5,
    color: "#e8693b",
  },
  {
    key: "severe",
    label: "很高",
    range: "50–75%",
    min: 0.5,
    max: 0.75,
    color: "#c93f24",
  },
  {
    key: "critical",
    label: "极高",
    range: "≥75%",
    min: 0.75,
    max: Number.POSITIVE_INFINITY,
    color: "#9c1f18",
  },
];

/**
 * 占比 → 分档。
 *
 * 非法值落最小档而不是最高档：数据坏掉时不该把模块标成「极高风险」，
 * 那会让人去查一个根本没问题的模块。
 */
export function riskBandOf(share: number): RiskBand {
  if (!Number.isFinite(share) || share <= 0) return RISK_BANDS[0];
  // 从高到低找第一个够得着的档，避免依赖数组顺序
  for (let index = RISK_BANDS.length - 1; index >= 1; index -= 1) {
    const band = RISK_BANDS[index];
    if (band && share >= band.min) return band;
  }
  return RISK_BANDS[1] ?? RISK_BANDS[0];
}
