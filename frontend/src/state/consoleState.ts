/**
 * 控制台的页面状态，唯一来源是 URL。
 *
 * 为什么这么做：页面状态原先散落在各处——`App`、`RiskListPage`、`DatasetPage`、
 * `TrainingPage`、`DebugPage` 各自持有一份 `repositoryId`，页面的筛选条件（风险等级、
 * 排序、页码）则是组件内部 `useState`。后果有三个，都能在界面上直接看到：
 *
 * 1. 在数据集页选了仓库，切到训练页要重新选一遍；顶栏写着仓库 A、页面下拉却是 B；
 * 2. 筛选「高风险」翻到第 3 页，点进详情再返回，筛选和页码全丢；
 * 3. 每加一个页面就要再加一份仓库状态、再加一组 props、再在 `navigate` 里加个分支。
 *
 * 把状态搬进 URL 之后，「仓库」在物理上只有一份，不可能不一致；详情页返回能原样恢复；
 * 链接可以直接分享；`navigate` 的 if 分支也不再需要。
 *
 * 取舍：URL 会变长，且所有状态都是字符串。可接受——这些都是短值，而换来的是
 * 唯一状态源。真需要藏起来的状态（如弹窗开合）才留在组件里。
 */

import { useSyncExternalStore } from "react";

import type { RiskSort, TrendGranularity } from "../api/types";
import type { FeatureSet } from "../api/samples";
import { DEFAULT_PAGE_SIZE } from "../api/predictions";
import { DEFAULT_RISK_SORT } from "../utils/riskList";
import type { RiskLevel } from "../utils/risk";

/** 页面标识。`detail` 是风险列表的下钻，不进主导航。 */
export type ConsoleView =
  | "repositories"
  | "risks"
  | "detail"
  | "dashboard"
  | "datasets"
  | "training"
  | "evaluation"
  | "models"
  | "predict"
  | "gridcheck"
  | "debug";

export interface ConsoleState {
  view: ConsoleView;
  /** 当前仓库；null 表示未选，页面可自行决定是否回落到第一个已完成的仓库 */
  repo: number | null;
  /** 当前提交哈希；仅 `detail` 视图有意义 */
  commit: string | null;
  /** 跨页面共享的模型选择；null 表示沿用当前生效模型 */
  model: number | null;
  /** 训练页要预选的公开数据集；null 表示未指定 */
  dataset: number | null;
  /** 风险等级筛选；null 表示不筛 */
  level: RiskLevel | null;
  sort: RiskSort;
  /** 页码，从 1 开始 */
  page: number;
  size: number;
  granularity: TrendGranularity;
  featureSet: FeatureSet;
  /** 显式演示模式：仅前端样例数据，不调用缺失接口 */
  demo: boolean;
}

/** 默认状态：仓库管理页、不筛等级、按概率降序、第一页。 */
export const DEFAULT_CONSOLE_STATE: ConsoleState = {
  view: "repositories",
  repo: null,
  commit: null,
  model: null,
  dataset: null,
  level: null,
  sort: DEFAULT_RISK_SORT,
  page: 1,
  size: DEFAULT_PAGE_SIZE,
  granularity: "month",
  featureSet: "kamei14",
  demo: false,
};

const VIEWS: readonly ConsoleView[] = [
  "repositories",
  "risks",
  "detail",
  "dashboard",
  "datasets",
  "training",
  "evaluation",
  "models",
  "predict",
  "gridcheck",
  "debug",
];

/** 提交级筛选只有「有缺陷 / 无缺陷」两种；旧链接里的 MEDIUM 视为不筛选。 */
const LEVELS: readonly RiskLevel[] = ["HIGH", "LOW"];

/** 页码上限：防止 URL 被手改成 1e9 之类的值把后端打穿。 */
const MAX_PAGE = 10000;
const MAX_SIZE = 200;

/** 解析正整数；非法或越界时回落到默认值。 */
function toInt(raw: string | null, fallback: number, min: number, max: number): number {
  const parsed = Number(raw);
  if (!Number.isInteger(parsed) || parsed < min || parsed > max) return fallback;
  return parsed;
}

/** 从查询串解析出完整状态；任何非法值都回落到默认值而不是抛错。 */
export function parseConsoleState(search: string): ConsoleState {
  const params = new URLSearchParams(search);

  const view = params.get("view");
  const repo = params.get("repo");
  const commit = params.get("commit");
  const model = params.get("model");
  const dataset = params.get("dataset");
  const level = params.get("level");
  const sort = params.get("sort");
  const granularity = params.get("granularity");
  const featureSet = params.get("featureSet");
  const demo = params.get("demo") === "1";

  const repoId = repo === null ? null : toInt(repo, 0, 1, Number.MAX_SAFE_INTEGER);
  const commitHash = commit && commit.trim() ? commit.trim() : null;
  const modelId = model === null ? null : toInt(model, 0, 1, Number.MAX_SAFE_INTEGER);
  const datasetId = dataset === null ? null : toInt(dataset, 0, 1, Number.MAX_SAFE_INTEGER);

  // 没有 view 参数时的推断顺序与改造前一致：有 commit 进详情，有 repo 进风险列表
  const inferredView: ConsoleView = commitHash
    ? "detail"
    : repoId !== null
      ? "risks"
      : "repositories";

  return {
    view: VIEWS.includes(view as ConsoleView) ? (view as ConsoleView) : inferredView,
    repo: repoId === null || repoId < 1 ? null : repoId,
    commit: commitHash,
    model: modelId === null || modelId < 1 ? null : modelId,
    dataset: datasetId === null || datasetId < 1 ? null : datasetId,
    level: LEVELS.includes(level as RiskLevel) ? (level as RiskLevel) : null,
    sort: sort === "time_desc" ? "time_desc" : DEFAULT_RISK_SORT,
    page: toInt(params.get("page"), 1, 1, MAX_PAGE),
    size: toInt(params.get("size"), DEFAULT_PAGE_SIZE, 1, MAX_SIZE),
    granularity: granularity === "week" ? "week" : "month",
    featureSet: featureSet === "kamei14+semantic" ? "kamei14+semantic" : "kamei14",
    demo,
  };
}

/** 把状态序列化成查询串；默认值不写入，保持 URL 干净可读。 */
export function stringifyConsoleState(state: ConsoleState): string {
  const params = new URLSearchParams();

  if (state.view !== DEFAULT_CONSOLE_STATE.view) params.set("view", state.view);
  if (state.repo !== null) params.set("repo", String(state.repo));
  if (state.commit) params.set("commit", state.commit);
  if (state.model !== null) params.set("model", String(state.model));
  if (state.dataset !== null) params.set("dataset", String(state.dataset));
  if (state.level !== null) params.set("level", state.level);
  if (state.sort !== DEFAULT_CONSOLE_STATE.sort) params.set("sort", state.sort);
  if (state.page !== 1) params.set("page", String(state.page));
  if (state.size !== DEFAULT_CONSOLE_STATE.size) params.set("size", String(state.size));
  if (state.granularity !== DEFAULT_CONSOLE_STATE.granularity) {
    params.set("granularity", state.granularity);
  }
  if (state.featureSet !== DEFAULT_CONSOLE_STATE.featureSet) {
    params.set("featureSet", state.featureSet);
  }
  if (state.demo) params.set("demo", "1");

  return params.toString();
}

/**
 * 切换仓库、筛选条件或每页条数时，页码必须回到 1。
 *
 * 不这么做会出现「筛了高风险但停在第 8 页，而高风险只有 2 页」→ 用户看到空列表，
 * 以为筛选坏了。这条之前在风险列表页是手写的，现在统一在状态层处理，
 * 新增页面不会再漏。
 */
const RESET_PAGE_KEYS: readonly (keyof ConsoleState)[] = [
  "repo",
  "model",
  "level",
  "sort",
  "size",
  "featureSet",
];

/** 合并 patch，并施加「换筛选就回第一页」的规则。 */
export function mergeConsoleState(
  current: ConsoleState,
  patch: Partial<ConsoleState>,
): ConsoleState {
  const next = { ...current, ...patch };
  const changedFilter =
    patch.page === undefined && RESET_PAGE_KEYS.some((key) => patch[key] !== undefined);
  if (changedFilter) next.page = 1;
  return next;
}

// ---- 外部 store：让 URL 成为可订阅的状态源 ----

let listeners: (() => void)[] = [];
let cachedSearch = "\u0000";
let cachedState: ConsoleState = DEFAULT_CONSOLE_STATE;

function emit(): void {
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners = [...listeners, listener];
  return () => {
    listeners = listeners.filter((item) => item !== listener);
  };
}

/**
 * 读取当前快照。
 *
 * 必须按 `location.search` 缓存：`useSyncExternalStore` 要求同一份状态返回同一个对象引用，
 * 每次新建对象会触发无限重渲染。
 */
function getSnapshot(): ConsoleState {
  const search = typeof window === "undefined" ? "" : window.location.search;
  if (search !== cachedSearch) {
    cachedSearch = search;
    cachedState = parseConsoleState(search);
  }
  return cachedState;
}

/** 服务端渲染时的快照；本项目是纯 SPA，仅为满足 API 要求。 */
function getServerSnapshot(): ConsoleState {
  return DEFAULT_CONSOLE_STATE;
}

/** 把状态写回地址栏并通知订阅者。 */
export function writeConsoleState(
  patch: Partial<ConsoleState>,
  mode: "push" | "replace" = "push",
): void {
  if (typeof window === "undefined") return;
  const next = mergeConsoleState(getSnapshot(), patch);
  const search = stringifyConsoleState(next);
  const url = search ? `${window.location.pathname}?${search}` : window.location.pathname;

  if (mode === "push") window.history.pushState(null, "", url);
  else window.history.replaceState(null, "", url);

  cachedSearch = window.location.search;
  cachedState = next;
  emit();
}

/**
 * 导航到某个视图。
 *
 * 换视图时默认清掉 `commit`（它只对详情页有意义），避免从详情页切走后再回来时
 * 带着一份过期的提交。要在详情页之间跳转时显式传 `commit`。
 */
export function goTo(patch: Partial<ConsoleState> & { view: ConsoleView }): void {
  const current = getSnapshot();
  const clearsCommit =
    patch.view !== "detail" && patch.commit === undefined && current.commit !== null;
  writeConsoleState(clearsCommit ? { ...patch, commit: null } : patch, "push");
}

/** 读当前状态（非组件环境用，如事件回调里）。 */
export function readConsoleState(): ConsoleState {
  return getSnapshot();
}

/**
 * 测试专用：重置缓存并把地址栏拉到给定状态。
 *
 * 单例 store 在测试之间不会自动清空，上一个用例留下的筛选条件会污染下一个，
 * 表现为「单独跑过、一起跑失败」。每个用例开头都要调一次。
 */
export function resetConsoleStoreForTests(initial: Partial<ConsoleState> = {}): void {
  cachedSearch = "\u0000";
  cachedState = { ...DEFAULT_CONSOLE_STATE, ...initial };
  if (typeof window !== "undefined") {
    const search = stringifyConsoleState(cachedState);
    window.history.replaceState(
      null,
      "",
      search ? `${window.location.pathname}?${search}` : window.location.pathname,
    );
  }
  emit();
}

/** 组件里订阅控制台状态。 */
export function useConsoleState(): ConsoleState {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}

/** 组件里需要一个稳定的写入口时用。 */
export const setConsoleState = writeConsoleState;

// 浏览器前进 / 后退与手改地址栏都会触发 popstate，此时只需通知重读
if (typeof window !== "undefined") {
  window.addEventListener("popstate", () => {
    cachedSearch = "\u0000";
    emit();
  });
}
