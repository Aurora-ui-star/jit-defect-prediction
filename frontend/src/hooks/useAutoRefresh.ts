import { useEffect, useRef } from "react";

/**
 * 「数据可能变了」的跨页面广播。
 *
 * 训练、预测、清洗这些动作发生在别的页面，完成后调用 `notifyDataChanged()`；
 * 其它页面通过 `useAutoRefresh` 收到通知后自行重拉数据，因此不需要用户点刷新。
 */
export const DATA_CHANGED_EVENT = "jit:data-changed";

/** 广播一次「数据变了」。不依赖任何全局状态，事件只在当前页面存活。 */
export function notifyDataChanged(): void {
  window.dispatchEvent(new Event(DATA_CHANGED_EVENT));
}

/**
 * 页面级自动刷新：切回标签页、窗口重新聚焦、或其它页面广播数据变更时触发。
 *
 * @param onRefresh 重新拉取数据的回调；内部用 ref 保存，不必用 useCallback 包裹。
 * @param options.minIntervalMs 两次刷新的最小间隔，避免 focus 与事件连续触发打爆接口。
 */
export function useAutoRefresh(
  onRefresh: () => void,
  options: { minIntervalMs?: number } = {},
): void {
  const { minIntervalMs = 1000 } = options;
  const callbackRef = useRef(onRefresh);
  const lastRunRef = useRef(0);

  useEffect(() => {
    callbackRef.current = onRefresh;
  }, [onRefresh]);

  useEffect(() => {
    const trigger = () => {
      const now = Date.now();
      if (now - lastRunRef.current < minIntervalMs) return;
      lastRunRef.current = now;
      callbackRef.current();
    };
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") trigger();
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("focus", trigger);
    window.addEventListener(DATA_CHANGED_EVENT, trigger);
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.removeEventListener("focus", trigger);
      window.removeEventListener(DATA_CHANGED_EVENT, trigger);
    };
  }, [minIntervalMs]);
}
