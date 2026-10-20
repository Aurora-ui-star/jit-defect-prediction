/**
 * 设计令牌：与 Figma 设计稿（file HAiTgUG9SwkuRPitwjfDO2）保持一致。
 *
 * 4 个画框共用的视觉口径集中在此处，避免各页面各写一套颜色。
 * 改主题时优先改这里，antd 的 ConfigProvider 也从这里取值。
 */

/** 品牌主色（Figma 顶栏 logo、主按钮、链接） */
export const BRAND = "#1677ff";

/** 顶栏背景（Figma 为深色 #1E1E1E，文字反白） */
export const HEADER_BG = "#1e1e1e";
export const HEADER_TEXT = "#ffffff";
export const HEADER_TEXT_MUTED = "rgba(255,255,255,0.65)";

/** 风险等级三色，与 Figma 标签、进度条、计数一致 */
export const RISK_COLOR = {
  HIGH: "#f5222d",
  MEDIUM: "#fa8c16",
  LOW: "#52c41a",
} as const;

/** 等级标签的浅底（Figma 用带浅色背景的胶囊标签） */
export const RISK_TAG_BG = {
  HIGH: "#fff1f0",
  MEDIUM: "#fff7e6",
  LOW: "#f6ffed",
} as const;

/** 分析状态：已完成绿、分析中蓝、连接失败红 */
export const STATUS_COLOR = {
  QUEUED: "#8c8c8c",
  RUNNING: BRAND,
  DONE: "#52c41a",
  FAILED: "#f5222d",
} as const;

/** 页面内容区最大宽度与内边距 */
export const PAGE_MAX_WIDTH = 1440;
export const PAGE_PADDING = 24;

/** 卡片圆角与间距 */
export const CARD_RADIUS = 8;
export const GAP = 16;

/** 表格行高（Figma 行距较大，便于扫读） */
export const ROW_HEIGHT = 56;
