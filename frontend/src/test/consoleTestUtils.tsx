/**
 * 页面测试的公共 setup：把控制台状态写进 `location.search`，再渲染页面。
 *
 * 改造后页面不再收 `repositoryId` / `commitHash` 这类 props，状态统一从 URL 读，
 * 所以测试也必须通过 URL 来「摆好初始状态」。这样测出来的就是用户真实遇到的路径
 * （刷新、分享链接、从详情返回），比直接塞 props 更接近真实。
 */

import { render } from "@testing-library/react";
import type { RenderResult } from "@testing-library/react";
import { App as AntApp } from "antd";
import type { ReactElement } from "react";

import {
  parseConsoleState,
  resetConsoleStoreForTests,
  writeConsoleState,
} from "../state/consoleState";
import type { ConsoleState } from "../state/consoleState";
import { resetRepositoriesStore } from "../state/repositories";

/**
 * 重置控制台状态与仓库缓存，并把地址栏清干净。
 *
 * 每个用例开头都要调：`consoleState` 是模块级单例，上一个用例留下的筛选条件
 * 会污染下一个，表现为「单独跑过、一起跑失败」这种最难查的偶发失败。
 */
export function resetConsole(initial: Partial<ConsoleState> = {}): void {
  resetConsoleStoreForTests(initial);
  resetRepositoriesStore();
}

/**
 * 按给定状态渲染页面。
 *
 * @example
 * renderWithState(<RiskListPage />, { repo: 5, level: "HIGH", page: 3 })
 */
export function renderWithState(
  ui: ReactElement,
  initial: Partial<ConsoleState> = {},
): RenderResult {
  resetConsole(initial);
  // 先写进 URL，页面挂载时读到的就是这份状态
  writeConsoleState(initial, "replace");
  // 包一层 antd 的 App：页面里 `AntApp.useApp()` 拿到的 message / modal
  // 依赖这个 context，不包的话在测试里是 undefined，
  // 调用 `message.success(...)` 会直接抛 "not a function"。
  // 真实入口（main.tsx → App.tsx）本来就包了这一层，测试跟上才算同一环境。
  return render(<AntApp>{ui}</AntApp>);
}

/** 读当前地址栏里的状态，断言「点击后 URL 变成什么」时用。 */
export function currentConsoleState(): ConsoleState {
  return parseConsoleState(window.location.search);
}

/** 取当前查询串，便于断言具体参数。 */
export function currentSearch(): URLSearchParams {
  return new URLSearchParams(window.location.search);
}
