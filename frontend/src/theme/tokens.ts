/**
 * 设计令牌的 TypeScript 投影。
 *
 * 权威来源是 `styles/tokens.css`：CSS 变量负责页面与组件；这里只保留
 * ECharts、内联 SVG 等必须使用具体字符串的场景。两处取值必须保持一致，
 * 新增语义色时先改 CSS，再补这里的富文本/图表值。
 */

/* ---------- 品牌 ---------- */

/** 主色：链接、主按钮、选中态 */
export const BRAND = "#3558e8";

/** 主色的浅底，用于选中导航项、标签、图表面积 */
export const BRAND_SOFT = "#edf1ff";

/** 品牌渐变的另一端，仅用于 Logo 与强调块 */
export const BRAND_DEEP = "#203aa5";

/** 侧栏底色；默认浅色，夜间模式由 CSS 变量覆盖 */
export const SIDEBAR_BG = "#ffffff";

/* ---------- 底色与描边 ---------- */

/** 页面底色 */
export const SURFACE = "#f4f6fa";

/** 卡片底色 */
export const CARD_BG = "#ffffff";

/** 卡片描边 */
export const BORDER = "#e3e7ef";

/** 分隔线（表格行、卡片内部） */
export const DIVIDER = "#edf0f5";

/* ---------- 文字 ---------- */

export const TEXT = "#111827";
export const TEXT_SECONDARY = "#566174";
export const TEXT_MUTED = "#818b9c";

/* ---------- 风险等级 ---------- */

/**
 * 三色用于文字、进度条、图表。
 * 取值比 antd 预设更深一档——浅灰卡片上若用 #f5222d 这类高饱和色，正文会发飘。
 */
export const RISK_COLOR = {
  HIGH: "#d92d20",
  MEDIUM: "#ad5b08",
  LOW: "#087a55",
} as const;

/** 等级标签的浅底（与 RISK_COLOR 成对使用） */
export const RISK_TAG_BG = {
  HIGH: "#fff1ef",
  MEDIUM: "#fff6e8",
  LOW: "#eafaf4",
} as const;

/** 分析状态：排队灰、解析中蓝、完成绿、失败红 */
export const STATUS_COLOR = {
  QUEUED: "#818b9c",
  RUNNING: BRAND,
  DONE: "#087a55",
  FAILED: "#d92d20",
} as const;

/* ---------- 尺寸 ---------- */

/** 内容区左右内边距：随视口放大，宽屏不显得空、窄屏不局促 */
export const PAGE_PADDING = "clamp(20px, 2.2vw, 36px)";

/** 卡片圆角（app 化观感：比 8px 更圆） */
export const CARD_RADIUS = 18;

/** 卡片之间的间距 */
export const GAP = 20;

/** 表格行高：容纳「名称 + 路径」双行且留出呼吸感 */
export const ROW_HEIGHT = 60;

/* ---------- 字体 ---------- */

/**
 * 字体栈。
 *
 * Inter 通过 `@fontsource-variable/inter` 自托管（只加载 latin 子集，约 48 kB），
 * 负责拉丁字母与数字——数字要等宽对齐，靠 `font-variant-numeric: tabular-nums`。
 * 中文回落到微软雅黑 UI（比旧版雅黑更清晰）；macOS 上优先苹方。
 */
export const FONT_STACK = [
  '"Inter Variable"',
  "Inter",
  "-apple-system",
  '"Segoe UI"',
  '"Microsoft YaHei UI"',
  '"Microsoft YaHei"',
  '"PingFang SC"',
  '"Hiragino Sans GB"',
  "system-ui",
  "sans-serif",
].join(", ");
