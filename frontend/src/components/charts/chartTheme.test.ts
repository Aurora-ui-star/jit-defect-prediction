// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { readChartTheme } from "./chartTheme";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("chartTheme", () => {
  it("从同一组 CSS 令牌读取图表语义色", () => {
    const values: Record<string, string> = {
      "--brand": "#3558e8",
      "--text-2": "#566174",
      "--muted": "#818b9c",
      "--divider": "#edf0f5",
      "--card-bg": "#ffffff",
      "--high": "#d92d20",
      "--medium": "#ad5b08",
      "--low": "#087a55",
    };
    vi.stubGlobal(
      "getComputedStyle",
      vi.fn(() => ({
        getPropertyValue: (name: string) => values[name] ?? "",
      })),
    );

    expect(readChartTheme(document.documentElement)).toEqual({
      brand: "#3558e8",
      text: "#566174",
      muted: "#818b9c",
      grid: "#edf0f5",
      surface: "#ffffff",
      high: "#d92d20",
      medium: "#ad5b08",
      low: "#087a55",
    });
  });
});
