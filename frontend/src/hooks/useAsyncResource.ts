import { useCallback, useEffect, useRef, useState } from "react";
import type { DependencyList } from "react";

import { asApiError } from "../api/client";
import type { ApiError } from "../api/client";

export interface AsyncResourceState<T> {
  data: T | null;
  loading: boolean;
  error: ApiError | null;
  reload: () => Promise<void>;
  setData: (value: T | null) => void;
}

interface UseAsyncResourceOptions<T> {
  enabled?: boolean;
  initialData?: T | null;
}

/**
 * 轻量异步资源 Hook。
 *
 * 用请求序号而不是每个页面手动维护 `cancelled`：依赖变化或卸载后，旧请求即使
 * 后返回也不能覆盖新结果。页面只需提供 loader 与依赖。
 */
export function useAsyncResource<T>(
  loader: () => Promise<T>,
  deps: DependencyList,
  options: UseAsyncResourceOptions<T> = {},
): AsyncResourceState<T> {
  const { enabled = true, initialData = null } = options;
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  const [data, setData] = useState<T | null>(initialData);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<ApiError | null>(null);
  const requestRef = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      requestRef.current += 1;
    };
  }, []);

  const run = useCallback(async () => {
    const requestId = ++requestRef.current;
    setLoading(true);
    setError(null);
    try {
      const result = await loaderRef.current();
      if (!mountedRef.current || requestId !== requestRef.current) return;
      setData(result);
    } catch (cause) {
      if (!mountedRef.current || requestId !== requestRef.current) return;
      setError(asApiError(cause));
    } finally {
      if (mountedRef.current && requestId === requestRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return;
    }
    void run();
    return () => {
      requestRef.current += 1;
    };
    // 页面通过 deps 明确声明哪些值变化需要重新请求。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, run, ...deps]);

  return { data, loading, error, reload: run, setData };
}
