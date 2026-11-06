import { useEffect, useState } from "react";

import { RISK_COLOR } from "../../theme/tokens";

export interface ChartTheme {
  brand: string;
  text: string;
  muted: string;
  grid: string;
  surface: string;
  high: string;
  medium: string;
  low: string;
}

const FALLBACK: ChartTheme = {
  brand: "#3b63f3",
  text: "#52627a",
  muted: "#73839a",
  grid: "#d7e1f0",
  surface: "#ffffff",
  high: RISK_COLOR.HIGH,
  medium: RISK_COLOR.MEDIUM,
  low: RISK_COLOR.LOW,
};

function readVar(style: CSSStyleDeclaration, name: string, fallback: string): string {
  return style.getPropertyValue(name).trim() || fallback;
}

/**
 * 从 CSS 令牌读取图表配色。
 *
 * ECharts 需要具体颜色字符串，不能直接消费 CSS 变量；运行时读取可以保证图表与
 * 表格、标签共用同一组语义色，且切换夜间模式后颜色不漂移。
 */
export function readChartTheme(
  element: HTMLElement | null = typeof document === "undefined"
    ? null
    : document.documentElement,
): ChartTheme {
  if (!element || typeof getComputedStyle !== "function") return FALLBACK;
  const style = getComputedStyle(element);
  return {
    brand: readVar(style, "--brand", FALLBACK.brand),
    text: readVar(style, "--text-2", FALLBACK.text),
    muted: readVar(style, "--muted", FALLBACK.muted),
    grid: readVar(style, "--divider", FALLBACK.grid),
    surface: readVar(style, "--card-bg", FALLBACK.surface),
    high: readVar(style, "--high", FALLBACK.high),
    medium: readVar(style, "--medium", FALLBACK.medium),
    low: readVar(style, "--low", FALLBACK.low),
  };
}

/** 订阅根节点主题变化；切换夜间模式时让 ECharts 重新取色。 */
export function useChartTheme(): ChartTheme {
  const [theme, setTheme] = useState<ChartTheme>(() => readChartTheme());

  useEffect(() => {
    if (typeof MutationObserver === "undefined" || typeof document === "undefined") {
      return;
    }
    const observer = new MutationObserver(() => setTheme(readChartTheme()));
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => observer.disconnect();
  }, []);

  return theme;
}
