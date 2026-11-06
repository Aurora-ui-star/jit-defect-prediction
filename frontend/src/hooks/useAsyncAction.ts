import { useCallback, useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import type { ApiError } from "../api/client";

export interface AsyncActionState<TArgs extends unknown[], TResult> {
  run: (...args: TArgs) => Promise<TResult | null>;
  loading: boolean;
  error: ApiError | null;
  reset: () => void;
}

/**
 * 统一变更操作状态：按钮 loading、错误展示与重试都从同一处读取。
 * 失败时返回 null 而不向调用方抛出，避免每个页面重复 try/catch。
 */
export function useAsyncAction<TArgs extends unknown[], TResult>(
  action: (...args: TArgs) => Promise<TResult>,
): AsyncActionState<TArgs, TResult> {
  const actionRef = useRef(action);
  actionRef.current = action;
  const mountedRef = useRef(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const run = useCallback(async (...args: TArgs) => {
    setLoading(true);
    setError(null);
    try {
      return await actionRef.current(...args);
    } catch (cause) {
      if (mountedRef.current) setError(asApiError(cause));
      return null;
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, []);

  const reset = useCallback(() => setError(null), []);

  return { run, loading, error, reset };
}
