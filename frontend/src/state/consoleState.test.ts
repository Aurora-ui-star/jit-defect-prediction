// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import {
  DEFAULT_CONSOLE_STATE,
  parseConsoleState,
  stringifyConsoleState,
} from "./consoleState";

describe("consoleState 演示模式", () => {
  it("默认关闭，demo=1 时开启", () => {
    expect(DEFAULT_CONSOLE_STATE.demo).toBe(false);
    expect(parseConsoleState("demo=1").demo).toBe(true);
    expect(parseConsoleState("view=training").demo).toBe(false);
  });

  it("演示模式写入 URL，关闭后从 URL 移除", () => {
    const demoState = { ...DEFAULT_CONSOLE_STATE, demo: true };
    expect(stringifyConsoleState(demoState)).toContain("demo=1");
    expect(stringifyConsoleState(DEFAULT_CONSOLE_STATE)).not.toContain("demo=1");
  });
});
