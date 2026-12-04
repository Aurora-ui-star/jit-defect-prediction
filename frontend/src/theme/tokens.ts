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
  primary: "#2456a6",
  onPrimary: "#ffffff",
  primaryContainer: "#d8e3ff",
  onPrimaryContainer: "#071b4a",
  primaryState: "rgba(36, 86, 166, 0.09)",
  secondary: "#a95336",
  onSecondary: "#ffffff",
  secondaryContainer: "#ffdbd0",
  onSecondaryContainer: "#3a0b00",
  tertiary: "#5c7462",
  onTertiary: "#ffffff",
  tertiaryContainer: "#dce8d8",
  onTertiaryContainer: "#142015",
  error: "#b3261e",
  onError: "#ffffff",
  errorContainer: "#ffdad6",
  onErrorContainer: "#410002",
  warning: "#8a5a00",
  onWarning: "#ffffff",
  warningContainer: "#ffedc2",
  onWarningContainer: "#2b1b00",
  success: "#1f6b45",
  onSuccess: "#ffffff",
  successContainer: "#c6f0d9",
  onSuccessContainer: "#00210e",
  surface: "#f5f1ea",
  surfaceDim: "#e7e0d5",
  surfaceContainerLowest: "#fffdf9",
  surfaceContainerLow: "#faf7f1",
  surfaceContainer: "#f0ebe2",
  surfaceContainerHigh: "#e9e2d7",
  surfaceContainerHighest: "#e1d9cc",
  surfaceVariant: "#d8d0c3",
  onSurface: "#1b232b",
  onSurfaceVariant: "#58636c",
  outline: "#7a817f",
  outlineVariant: "#d5d2c9",
  inverseSurface: "#2b3234",
  inverseOnSurface: "#f2f0ea",
  scrim: "rgba(17, 24, 28, 0.38)",
};

export const MATERIAL_DARK: MaterialScheme = {
  primary: "#afc6ff",
  onPrimary: "#0a2a66",
  primaryContainer: "#1a438f",
  onPrimaryContainer: "#d9e3ff",
  primaryState: "rgba(175, 198, 255, 0.12)",
  secondary: "#ffb59f",
  onSecondary: "#5a1e0c",
  secondaryContainer: "#7a2f1c",
  onSecondaryContainer: "#ffdbd0",
  tertiary: "#b5ccb8",
  onTertiary: "#213528",
  tertiaryContainer: "#3c5344",
  onTertiaryContainer: "#d1e8d4",
  error: "#ffb4ab",
  onError: "#690005",
  errorContainer: "#93000a",
  onErrorContainer: "#ffdad6",
  warning: "#ffd166",
  onWarning: "#3d2a00",
  warningContainer: "#6b4a00",
  onWarningContainer: "#ffe7ae",
  success: "#8bd5a4",
  onSuccess: "#00391c",
  successContainer: "#00522b",
  onSuccessContainer: "#a8f0c0",
  surface: "#121619",
  surfaceDim: "#0c0f12",
  surfaceContainerLowest: "#171d21",
  surfaceContainerLow: "#1c2328",
  surfaceContainer: "#222b30",
  surfaceContainerHigh: "#2b353b",
  surfaceContainerHighest: "#354148",
  surfaceVariant: "#46545a",
  onSurface: "#f2f0ea",
  onSurfaceVariant: "#c5cbc7",
  outline: "#8c9892",
  outlineVariant: "#465450",
  inverseSurface: "#e5e2da",
  inverseOnSurface: "#2b3234",
  scrim: "rgba(0, 0, 0, 0.6)",
};

/* ---------- 品牌兼容导出 ---------- */

export const BRAND = MATERIAL_LIGHT.primary;
export const BRAND_SOFT = MATERIAL_LIGHT.primaryContainer;
export const BRAND_DEEP = MATERIAL_LIGHT.onPrimaryContainer;
export const SIDEBAR_BG = MATERIAL_LIGHT.surfaceContainerLow;

/* ---------- 底色与描边兼容导出 ---------- */

export const SURFACE = MATERIAL_LIGHT.surface;
export const CARD_BG = MATERIAL_LIGHT.surfaceContainerLowest;
export const BORDER = MATERIAL_LIGHT.outlineVariant;
export const DIVIDER = MATERIAL_LIGHT.surfaceVariant;

/* ---------- 文字兼容导出 ---------- */

export const TEXT = MATERIAL_LIGHT.onSurface;
export const TEXT_SECONDARY = MATERIAL_LIGHT.onSurfaceVariant;
export const TEXT_MUTED = "#6f7775";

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

/** 分析状态：排队灰、解析中主色、完成绿、失败红、已取消中性灰 */
export const STATUS_COLOR = {
  QUEUED: "#6f7775",
  RUNNING: BRAND,
  DONE: MATERIAL_LIGHT.success,
  FAILED: MATERIAL_LIGHT.error,
  // 取消是用户主动操作，不是故障，用中性灰而不是红色，避免误读成出错
  CANCELED: "#6f7775",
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
