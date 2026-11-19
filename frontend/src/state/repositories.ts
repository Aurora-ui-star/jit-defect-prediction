/**
 * 仓库列表：全站取一次，并负责「没选仓库时自动落到第一个已完成的仓库」。
 *
 * 此前这段逻辑在 `RiskListPage` 与 `DashboardPage` 里各写了一遍：
 * 拉列表 → `find(status === "DONE")` → `setRepositoryId` → 回头通知父组件同步 URL。
 * 两份代码迟早会漂移，而且每加一个需要仓库的页面就要写第三遍。
 *
 * 现在收敛到这里：拉一次、缓存住、自动选中的结果直接写进 URL（`repo` 参数），
 * 所有页面从 `useConsoleState().repo` 读，物理上只有一份。
 */

import { useEffect, useSyncExternalStore } from "react";

import { asApiError } from "../api/client";
import { fetchRepositories } from "../api/repositories";
import type { Repository } from "../api/types";
import { useConsoleState, writeConsoleState } from "../state/consoleState";

/** 只取一次，避免切页面时重复请求；参数不随页面变化。 */
const PAGE = 1;
/** 后端 `page_size_max` 上限为 100，超过会被静默截断。 */
const SIZE = 100;

interface RepositoriesStore {
  items: Repository[];
  loading: boolean;
  error: string | null;
  loaded: boolean;
}

let store: RepositoriesStore = { items: [], loading: false, error: null, loaded: false };
let listeners: (() => void)[] = [];
let inflight: Promise<void> | null = null;
/** 上次成功拉取的时刻；页面挂载时据此判断要不要重新校验。 */
let lastLoadedAt = 0;

function emit(): void {
  for (const listener of listeners) listener();
}

function update(patch: Partial<RepositoriesStore>): void {
  store = { ...store, ...patch };
  emit();
}

function subscribe(listener: () => void): () => void {
  listeners = [...listeners, listener];
  return () => {
    listeners = listeners.filter((item) => item !== listener);
  };
}

function getSnapshot(): RepositoriesStore {
  return store;
}

/**
 * 拉全量仓库列表。
 *
 * 后端单页上限是 `page_size_max`（默认 100），此前只取第 1 页，仓库超过 100 个时
 * 后面的会被静默丢弃，表现为「列表里看不到自己刚建的仓库」。这里按 total 翻页取完，
 * 并按 id 去重——翻页期间新建仓库会让后续页整体后移，可能出现重复项。
 */
async function fetchAllRepositories(): Promise<Repository[]> {
  const first = await fetchRepositories(PAGE, SIZE);
  const items = new Map<number, Repository>();
  for (const item of first.items) items.set(item.id, item);

  let page = PAGE + 1;
  while (items.size < first.total) {
    const next = await fetchRepositories(page, SIZE);
    if (next.items.length === 0) break;
    for (const item of next.items) items.set(item.id, item);
    page += 1;
  }
  return [...items.values()];
}

/**
 * 拉取仓库列表（幂等：并发调用共享同一个请求）。
 *
 * 失败时不抛错，只把错误写进 store——仓库列表挂了不该让整页白屏，
 * 各页面仍能显示自己的空态。
 */
export function loadRepositories(force = false): Promise<void> {
  if (inflight) return inflight;
  if (store.loaded && !force) return Promise.resolve();

  update({ loading: true, error: null });
  inflight = fetchAllRepositories()
    .then((items) => {
      lastLoadedAt = Date.now();
      update({ items, loading: false, loaded: true, error: null });
    })
    .catch((cause: unknown) => {
      update({ loading: false, loaded: true, error: asApiError(cause).message });
    })
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

/** 测试用：清掉缓存的仓库列表。 */
export function resetRepositoriesStore(): void {
  store = { items: [], loading: false, error: null, loaded: false };
  listeners = [];
  inflight = null;
  lastLoadedAt = 0;
  emit();
}

/**
 * 页面挂载时的轻量重校验：距上次成功拉取超过 `STALE_AFTER_MS` 就重新拉一次。
 *
 * 仓库列表是全站缓存，但「在仓库管理页接入新仓库」发生在别的页面，
 * 缓存不会自己更新，表现为数据集页的下拉里看不到刚接入的仓库。
 */
export function revalidateRepositories(): Promise<void> {
  return loadRepositories(Date.now() - lastLoadedAt > STALE_AFTER_MS);
}

/** 列表超过这个时间就认为可能过期（同一批页面切换不会重复请求）。 */
const STALE_AFTER_MS = 2000;

/** 从列表里挑一个默认仓库：优先已完成的（只有它才可能有预测结果），否则第一个。 */
export function pickDefaultRepository(items: Repository[]): Repository | null {
  return items.find((repo) => repo.status === "DONE") ?? items[0] ?? null;
}

/**
 * 组件里用仓库列表。
 *
 * 同时负责自动选中：URL 上没有 `repo` 而列表已就绪时，选一个默认仓库写回 URL。
 * 用 `replace` 而不是 `push`——这是修正地址栏，不是用户的一次跳转，
 * 否则用户按返回键会退回到「没有 repo」的同一页面。
 */
export function useRepositories(
  options: { autoSelect?: boolean; enabled?: boolean } = {},
): RepositoriesStore & {
  current: Repository | null;
  reload: () => Promise<void>;
} {
  const { autoSelect = true, enabled = true } = options;
  const state = useConsoleState();
  const snapshot = useSnapshotStore();

  useEffect(() => {
    if (enabled) void revalidateRepositories();
  }, [enabled]);

  useEffect(() => {
    if (!enabled || !autoSelect || snapshot.loading || snapshot.items.length === 0) return;
    if (state.repo !== null) return;
    const fallback = pickDefaultRepository(snapshot.items);
    if (fallback) writeConsoleState({ repo: fallback.id }, "replace");
  }, [autoSelect, enabled, snapshot.loading, snapshot.items, state.repo]);

  const current =
    state.repo === null
      ? null
      : (snapshot.items.find((repo) => repo.id === state.repo) ?? null);

  return {
    ...snapshot,
    current,
    reload: () => loadRepositories(true),
  };
}

/** 订阅模块级 store；与 consoleState 同一套做法。 */
function useSnapshotStore(): RepositoriesStore {
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}
