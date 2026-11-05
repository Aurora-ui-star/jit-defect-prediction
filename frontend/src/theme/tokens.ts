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

/* ---------- 尺寸刻度（与 index.css 的 :root 变量一一对应）----------

   ⚠️ 这里曾出过问题：tokens.ts 写 fontSize 15 / CARD_RADIUS 18 / paddingLG 22，
   而 CSS 变量写 14 / 16 / 24，两套数字谁也不知道对方的存在。
   结果是 antd 组件（按钮、表格、输入框）比原生元素大一圈，
   同一页面里两种字号混排——这才是「看起来不统一」的真正原因，
   不是配色问题。

   从现在起：**CSS 变量是唯一数值来源**，这里的常量只是给 JS 用的镜像，
   改一个必须同时改另一个。下方注释标了对应的 CSS 变量名。 */

/** 字号阶梯，对应 --fs-3xs … --fs-4xl */
export const FS = {
  x3s: 10, // --fs-3xs
  x2s: 11, // --fs-2xs
  xs: 12, // --fs-xs
  sm: 13, // --fs-sm
  md: 14, // --fs-md  ← 正文基准（antd fontSize 也用它）
  lg: 16, // --fs-lg
  xl: 20, // --fs-xl
  x2l: 26, // --fs-2xl
  x3l: 34, // --fs-3xl
  x4l: 46, // --fs-4xl
} as const;

/** 间距刻度，对应 --sp-1 … --sp-10 */
export const SPACE = {
  1: 2, // --sp-1
  2: 4, // --sp-2
  3: 6, // --sp-3
  4: 8, // --sp-4
  5: 10, // --sp-5
  6: 12, // --sp-6
  7: 16, // --sp-7
  8: 20, // --sp-8
  9: 24, // --sp-9
  10: 32, // --sp-10
} as const;

/** 圆角刻度，对应 --radius-xs … --radius-2xl */
export const RADIUS = {
  xs: 4, // --radius-xs
  sm: 6, // --radius-sm
  md: 8, // --radius-md  ← 输入框、按钮
  lg: 12, // --radius-lg
  xl: 16, // --radius-xl   ← 卡片
  x2l: 20, // --radius-2xl
} as const;

/* ---------- 尺寸 ---------- */

/** 内容区左右内边距：随视口放大，宽屏不显得空、窄屏不局促 */
export const PAGE_PADDING = "clamp(20px, 2.2vw, 36px)";

/** 卡片圆角：与 --radius-xl 一致 */
export const CARD_RADIUS = RADIUS.xl;

/** 卡片之间的间距：与 --sp-8 一致 */
export const GAP = SPACE[8];

/** 表格行高：容纳「名称 + 路径」双行且留出呼吸感 */
export const ROW_HEIGHT = 60;

/** 表格单元格纵向内边距：与 --sp-6 一致 */
export const CELL_PADDING_BLOCK = SPACE[6];

/** 卡片内边距：与 --sp-8 一致 */
export const CARD_PADDING = SPACE[8];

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
