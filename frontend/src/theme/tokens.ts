/**
 * Material 3-inspired 设计令牌的 TypeScript 投影。
 *
 * 权威来源是 `styles/tokens.css`。这里只保留 ECharts、内联 SVG 和 Ant Design
 * 主题等必须使用具体字符串的场景；新增角色色时先改 CSS，再同步这里。
 */

export interface MaterialScheme {
  primary: string;
  onPrimary: string;
  primaryContainer: string;
  onPrimaryContainer: string;
  primaryState: string;
  secondary: string;
  onSecondary: string;
  secondaryContainer: string;
  onSecondaryContainer: string;
  tertiary: string;
  onTertiary: string;
  tertiaryContainer: string;
  onTertiaryContainer: string;
  error: string;
  onError: string;
  errorContainer: string;
  onErrorContainer: string;
  warning: string;
  onWarning: string;
  warningContainer: string;
  onWarningContainer: string;
  success: string;
  onSuccess: string;
  successContainer: string;
  onSuccessContainer: string;
  surface: string;
  surfaceDim: string;
  surfaceContainerLowest: string;
  surfaceContainerLow: string;
  surfaceContainer: string;
  surfaceContainerHigh: string;
  surfaceContainerHighest: string;
  surfaceVariant: string;
  onSurface: string;
  onSurfaceVariant: string;
  outline: string;
  outlineVariant: string;
  inverseSurface: string;
  inverseOnSurface: string;
  scrim: string;
}

export const MATERIAL_LIGHT: MaterialScheme = {
  primary: "#3b63f3",
  onPrimary: "#ffffff",
  primaryContainer: "#e4eaff",
  onPrimaryContainer: "#0a1e64",
  primaryState: "rgba(59, 99, 243, 0.08)",
  secondary: "#007f70",
  onSecondary: "#ffffff",
  secondaryContainer: "#b8f5ea",
  onSecondaryContainer: "#002e28",
  tertiary: "#8a4f7d",
  onTertiary: "#ffffff",
  tertiaryContainer: "#ffd9ec",
  onTertiaryContainer: "#3a0f2d",
  error: "#d93025",
  onError: "#ffffff",
  errorContainer: "#ffe1de",
  onErrorContainer: "#410002",
  warning: "#8a5a00",
  onWarning: "#ffffff",
  warningContainer: "#ffedc2",
  onWarningContainer: "#2b1b00",
  success: "#007f70",
  onSuccess: "#ffffff",
  successContainer: "#b8f5ea",
  onSuccessContainer: "#002e28",
  surface: "#edf2fb",
  surfaceDim: "#dce4f0",
  surfaceContainerLowest: "#ffffff",
  surfaceContainerLow: "#f6f8fd",
  surfaceContainer: "#eef3fb",
  surfaceContainerHigh: "#e6edf8",
  surfaceContainerHighest: "#dfe8f5",
  surfaceVariant: "#d7e1f0",
  onSurface: "#162033",
  onSurfaceVariant: "#4d5e78",
  outline: "#73839a",
  outlineVariant: "#c3cfe2",
  inverseSurface: "#2b3445",
  inverseOnSurface: "#f0f4ff",
  scrim: "rgba(20, 32, 52, 0.32)",
};

export const MATERIAL_DARK: MaterialScheme = {
  primary: "#a8bcff",
  onPrimary: "#172c78",
  primaryContainer: "#2e4fb5",
  onPrimaryContainer: "#e5eaff",
  primaryState: "rgba(168, 188, 255, 0.11)",
  secondary: "#69e0cf",
  onSecondary: "#00382f",
  secondaryContainer: "#00574b",
  onSecondaryContainer: "#a9f7ec",
  tertiary: "#ffb0d3",
  onTertiary: "#4e1133",
  tertiaryContainer: "#722448",
  onTertiaryContainer: "#ffd9e9",
  error: "#ffb4ab",
  onError: "#690005",
  errorContainer: "#a81e15",
  onErrorContainer: "#ffdad6",
  warning: "#ffd166",
  onWarning: "#3d2a00",
  warningContainer: "#6b4a00",
  onWarningContainer: "#ffe7ae",
  success: "#69e0cf",
  onSuccess: "#00382f",
  successContainer: "#00574b",
  onSuccessContainer: "#a9f7ec",
  surface: "#0e1624",
  surfaceDim: "#0a101a",
  surfaceContainerLowest: "#141e2e",
  surfaceContainerLow: "#182438",
  surfaceContainer: "#1d2b42",
  surfaceContainerHigh: "#24344e",
  surfaceContainerHighest: "#2c3f5c",
  surfaceVariant: "#3a4d68",
  onSurface: "#f2f6ff",
  onSurfaceVariant: "#c4d0e4",
  outline: "#8a99b2",
  outlineVariant: "#40526c",
  inverseSurface: "#e7edf9",
  inverseOnSurface: "#263344",
  scrim: "rgba(0, 0, 0, 0.55)",
};

/* ---------- 品牌兼容导出 ---------- */

export const BRAND = MATERIAL_LIGHT.primary;
export const BRAND_SOFT = MATERIAL_LIGHT.primaryContainer;
export const BRAND_DEEP = MATERIAL_LIGHT.onPrimaryContainer;
export const SIDEBAR_BG = MATERIAL_LIGHT.surfaceContainerLowest;

/* ---------- 底色与描边兼容导出 ---------- */

export const SURFACE = MATERIAL_LIGHT.surface;
export const CARD_BG = MATERIAL_LIGHT.surfaceContainerLowest;
export const BORDER = MATERIAL_LIGHT.outlineVariant;
export const DIVIDER = MATERIAL_LIGHT.surfaceVariant;

/* ---------- 文字兼容导出 ---------- */

export const TEXT = MATERIAL_LIGHT.onSurface;
export const TEXT_SECONDARY = MATERIAL_LIGHT.onSurfaceVariant;
export const TEXT_MUTED = "#6f7e94";

/* ---------- 风险等级 ---------- */

export const RISK_COLOR = {
  HIGH: MATERIAL_LIGHT.error,
  MEDIUM: MATERIAL_LIGHT.warning,
  LOW: MATERIAL_LIGHT.success,
} as const;

/** 等级标签的 tonal container（与 RISK_COLOR 成对使用） */
export const RISK_TAG_BG = {
  HIGH: MATERIAL_LIGHT.errorContainer,
  MEDIUM: MATERIAL_LIGHT.warningContainer,
  LOW: MATERIAL_LIGHT.successContainer,
} as const;

/** 分析状态：排队灰、解析中主色、完成绿、失败红 */
export const STATUS_COLOR = {
  QUEUED: "#6f7e94",
  RUNNING: BRAND,
  DONE: MATERIAL_LIGHT.success,
  FAILED: MATERIAL_LIGHT.error,
} as const;

/* ---------- 尺寸 ---------- */

/** 内容区左右内边距 */
export const PAGE_PADDING = "clamp(20px, 2.2vw, 32px)";

/** 主卡片圆角 */
export const CARD_RADIUS = 20;

/** 卡片之间的间距 */
export const GAP = 24;

/** 表格行高 */
export const ROW_HEIGHT = 56;

/* ---------- 字体 ---------- */

/**
 * Instrument Sans 负责拉丁字母与数字；中文优先使用 Noto Sans SC，再回落雅黑 UI 或苹方。
 * 数字使用 tabular-nums 保证表格对齐。
 */
export const FONT_STACK = [
  '"Instrument Sans Variable"',
  '"Instrument Sans"',
  '"Noto Sans SC"',
  '"Microsoft YaHei UI"',
  '"Microsoft YaHei"',
  '"PingFang SC"',
  '"Hiragino Sans GB"',
  "system-ui",
  "sans-serif",
].join(", ");
