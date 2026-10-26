/**
 * 设计令牌 —— 全站视觉的唯一来源。
 *
 * 2026-10-20 重做：此前的深色顶栏 + 灰底白卡属于「后台管理」观感，
 * 与要表达的「面向评审员的工具」不符。现在改为：
 *   白底 + 灰色卡片 + 药丸式导航 + 大圆角 + 更克制的描边（无阴影）。
 * 改主题时只改这里与 index.css 的 :root 变量，页面代码不写死颜色。
 */

/* ---------- 品牌 ---------- */

/** 主色：链接、主按钮、选中态 */
export const BRAND = "#315efb";

/** 主色的浅底，用于选中导航项、标签、图表面积 */
export const BRAND_SOFT = "#edf2ff";

/** 品牌渐变的另一端，仅用于 Logo 与强调块 */
export const BRAND_DEEP = "#1f3fbf";

/** 深色侧栏，用于工作台导航 */
export const SIDEBAR_BG = "#0b1426";

/* ---------- 底色与描边 ---------- */

/** 页面底色 */
export const SURFACE = "#f4f6fb";

/** 卡片底色 */
export const CARD_BG = "#ffffff";

/** 卡片描边 */
export const BORDER = "#e4e9f2";

/** 分隔线（表格行、卡片内部） */
export const DIVIDER = "#edf0f5";

/* ---------- 文字 ---------- */

export const TEXT = "#101828";
export const TEXT_SECONDARY = "#5d6b82";
export const TEXT_MUTED = "#8b96a8";

/* ---------- 风险等级 ---------- */

/**
 * 三色用于文字、进度条、图表。
 * 取值比 antd 预设更深一档——浅灰卡片上若用 #f5222d 这类高饱和色，正文会发飘。
 */
export const RISK_COLOR = {
  HIGH: "#d92d20",
  MEDIUM: "#b86900",
  LOW: "#078a5b",
} as const;

/** 等级标签的浅底（与 RISK_COLOR 成对使用） */
export const RISK_TAG_BG = {
  HIGH: "#fef0ee",
  MEDIUM: "#fff6e6",
  LOW: "#eafaf3",
} as const;

/** 分析状态：排队灰、解析中蓝、完成绿、失败红 */
export const STATUS_COLOR = {
  QUEUED: "#8b96a8",
  RUNNING: BRAND,
  DONE: "#078a5b",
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
