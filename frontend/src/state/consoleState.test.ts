// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import {
  DEFAULT_CONSOLE_STATE,
  parseConsoleState,
  stringifyConsoleState,
} from "./consoleState";

describe("consoleState 共享模型选择", () => {
  it("解析合法模型 id，非法值回落到未选择", () => {
    expect(parseConsoleState("model=3").model).toBe(3);
    expect(parseConsoleState("model=0").model).toBeNull();
    expect(parseConsoleState("model=-1").model).toBeNull();
    expect(parseConsoleState("").model).toBeNull();
  });

  it("模型选择写入 URL，清除后从 URL 移除", () => {
    const selected = { ...DEFAULT_CONSOLE_STATE, model: 3 };
    expect(stringifyConsoleState(selected)).toContain("model=3");
    expect(stringifyConsoleState(DEFAULT_CONSOLE_STATE)).not.toContain("model=");
  });
});
