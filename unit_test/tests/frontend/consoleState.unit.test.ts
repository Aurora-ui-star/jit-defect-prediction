// @vitest-environment jsdom
// === AI 辅助说明 ===
// 本文件共 29 条测试用例
// [AI生成]：0 条
// [AI生成-人工修改]：28 条
// [手写]：1 条
// 使用工具：DeepSeek Harness（deepseek-v3.2）
// 提示词见：prompts/unit_frontend_state_11.md
/**
 * 控制台 URL 状态机的单元测试。
 *
 * 该模块只做「字符串 ↔ 状态」的纯变换，外加一个可订阅的 store；
 * 测试不渲染任何组件，只验证解析、序列化、合并规则与写回行为。
 */
import { beforeEach, describe, expect, it } from "vitest";

import {
  DEFAULT_CONSOLE_STATE,
  goTo,
  mergeConsoleState,
  parseConsoleState,
  readConsoleState,
  resetConsoleStoreForTests,
  stringifyConsoleState,
  writeConsoleState,
} from "../../../frontend/src/state/consoleState";

beforeEach(() => {
  resetConsoleStoreForTests();
});

describe("parseConsoleState —— 解析与兜底", () => {
  // 来源：[手写]
  it("空查询串得到默认状态", () => {
    const state = parseConsoleState("");
    expect(state).toEqual(DEFAULT_CONSOLE_STATE);
  });

  // 来源：[AI生成-人工修改]
  it("显式 view 与 repo 被解析", () => {
    const state = parseConsoleState("?view=risks&repo=3");
    expect(state.view).toBe("risks");
    expect(state.repo).toBe(3);
  });

  // 来源：[AI生成-人工修改]
  it("只有 repo 时推断为风险列表", () => {
    expect(parseConsoleState("?repo=3").view).toBe("risks");
  });

  // 来源：[AI生成-人工修改]
  it("只有 commit 时推断为详情页", () => {
    const state = parseConsoleState("?commit=abc123");
    expect(state.view).toBe("detail");
    expect(state.commit).toBe("abc123");
  });

  // 来源：[AI生成-人工修改]
  it("非法 view 回退到推断结果", () => {
    expect(parseConsoleState("?view=nope&repo=4").view).toBe("risks");
    expect(parseConsoleState("?view=nope").view).toBe("repositories");
  });

  // 来源：[AI生成-人工修改]
  it.each([
    ["?level=HIGH", "HIGH"],
    ["?level=LOW", "LOW"],
    ["?level=MEDIUM", null],
    ["?level=weird", null],
  ])("等级参数 %s 解析为 %s", (search, expected) => {
    // Arrange / Act
    const state = parseConsoleState(search);
    // Assert（已复核）
    expect(state.level).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it.each([
    ["?page=5", 5],
    ["?page=0", 1],
    ["?page=999999", 1],
    ["?page=abc", 1],
  ])("页码参数 %s 解析为 %i", (search, expected) => {
    expect(parseConsoleState(search).page).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it.each([
    ["?size=10", 10],
    ["?size=500", 20],
    ["?size=0", 20],
  ])("每页条数参数 %s 解析为 %i", (search, expected) => {
    expect(parseConsoleState(search).size).toBe(expected);
  });

  // 来源：[AI生成-人工修改]
  it("非法 repo 视为未选择，但仍保留推断出的视图", () => {
    const state = parseConsoleState("?repo=0");
    expect(state.repo).toBeNull();
    expect(state.view).toBe("risks");
  });

  // 来源：[AI生成-人工修改]
  it("sort/granularity/featureSet/demo 只接受约定值", () => {
    const state = parseConsoleState(
      "?sort=time_desc&granularity=week&featureSet=kamei14%2Bsemantic&demo=1",
    );
    expect(state.sort).toBe("time_desc");
    expect(state.granularity).toBe("week");
    expect(state.featureSet).toBe("kamei14+semantic");
    expect(state.demo).toBe(true);

    const fallback = parseConsoleState("?sort=x&granularity=y&featureSet=z&demo=0");
    expect(fallback.sort).toBe(DEFAULT_CONSOLE_STATE.sort);
    expect(fallback.granularity).toBe("month");
    expect(fallback.featureSet).toBe("kamei14");
    expect(fallback.demo).toBe(false);
  });
});

describe("stringifyConsoleState —— 序列化", () => {
  // 来源：[AI生成-人工修改]
  it("默认状态不写任何参数，保持 URL 干净", () => {
    expect(stringifyConsoleState(DEFAULT_CONSOLE_STATE)).toBe("");
  });

  // 来源：[AI生成-人工修改]
  it("非默认值按约定键名写出", () => {
    const search = stringifyConsoleState({
      ...DEFAULT_CONSOLE_STATE,
      view: "risks",
      repo: 3,
      level: "HIGH",
      page: 2,
      demo: true,
    });
    const params = new URLSearchParams(search);
    expect(params.get("view")).toBe("risks");
    expect(params.get("repo")).toBe("3");
    expect(params.get("level")).toBe("HIGH");
    expect(params.get("page")).toBe("2");
    expect(params.get("demo")).toBe("1");
  });

  // 来源：[AI生成-人工修改]
  it("解析与序列化可以往返", () => {
    const state = {
      ...DEFAULT_CONSOLE_STATE,
      view: "detail" as const,
      repo: 7,
      commit: "deadbeef",
      model: 12,
      level: "LOW" as const,
      sort: "time_desc" as const,
      page: 3,
      size: 50,
      granularity: "week" as const,
      featureSet: "kamei14+semantic" as const,
      demo: true,
    };
    expect(parseConsoleState(`?${stringifyConsoleState(state)}`)).toEqual(state);
  });
});

describe("mergeConsoleState —— 换筛选回第一页", () => {
  // 来源：[AI生成-人工修改]
  it("改仓库时页码回到 1", () => {
    const current = { ...DEFAULT_CONSOLE_STATE, page: 5 };
    expect(mergeConsoleState(current, { repo: 2 }).page).toBe(1);
  });

  // 来源：[AI生成-人工修改]
  it("改等级、排序、每页条数、特征集都回到第 1 页", () => {
    const current = { ...DEFAULT_CONSOLE_STATE, page: 5 };
    for (const patch of [
      { level: "HIGH" as const },
      { sort: "time_desc" as const },
      { size: 50 },
      { featureSet: "kamei14+semantic" as const },
    ]) {
      expect(mergeConsoleState(current, patch).page).toBe(1);
    }
  });

  // 来源：[AI生成-人工修改]
  it("显式给页码时不重置", () => {
    const current = { ...DEFAULT_CONSOLE_STATE, page: 5 };
    expect(mergeConsoleState(current, { page: 9 }).page).toBe(9);
  });

  // 来源：[AI生成-人工修改]
  it("只切换视图时保留页码", () => {
    const current = { ...DEFAULT_CONSOLE_STATE, page: 4 };
    expect(mergeConsoleState(current, { view: "dashboard" }).page).toBe(4);
  });
});

describe("store —— 写回地址栏与读取", () => {
  // 来源：[AI生成-人工修改]
  it("writeConsoleState 更新地址栏并让读取拿到新值", () => {
    // Arrange
    expect(readConsoleState().repo).toBeNull();

    // Act
    writeConsoleState({ repo: 3 });

    // Assert（已复核）
    expect(window.location.search).toContain("repo=3");
    expect(readConsoleState().repo).toBe(3);
  });

  // 来源：[AI生成-人工修改]
  it("goTo 离开详情页时清空 commit", () => {
    // Arrange
    writeConsoleState({ view: "detail", commit: "abc123", repo: 1 });

    // Act
    goTo({ view: "risks" });

    // Assert（已复核）
    expect(readConsoleState().commit).toBeNull();
    expect(readConsoleState().view).toBe("risks");
  });

  // 来源：[AI生成-人工修改]
  it("goTo 到详情页时保留显式传入的 commit", () => {
    // Arrange / Act
    goTo({ view: "detail", commit: "c0ffee" });

    // Assert（已复核）
    expect(readConsoleState().commit).toBe("c0ffee");
  });

  // 来源：[AI生成-人工修改]
  it("resetConsoleStoreForTests 把状态与地址栏一起重置", () => {
    // Arrange
    writeConsoleState({ repo: 9, page: 3 });

    // Act
    resetConsoleStoreForTests({ repo: 5 });

    // Assert（已复核）
    expect(readConsoleState().repo).toBe(5);
    expect(window.location.search).toContain("repo=5");
  });
});
