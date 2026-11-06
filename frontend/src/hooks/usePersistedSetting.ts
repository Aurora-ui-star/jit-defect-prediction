import { useCallback, useEffect, useRef, useState } from "react";

import { fetchSettings, isAuthEnabled, readToken, saveSettings } from "../api/auth";

const STORAGE_PREFIX = "jit-setting:";

/**
 * 页面级用户设置：本地立即可用，登录后同步到 `/me/settings`。
 *
 * 与 `useConsolePreferences` 分开：主题和侧栏属于全局偏好，这里的设置通常是
 * 某个工作台的草稿/筛选条件。未登录或未启用登录时不写服务端，避免测试与匿名
 * 演示环境互相污染。
 */
export function usePersistedSetting<T>(
  key: string,
  fallback: T,
): [T, (value: T | ((previous: T) => T)) => void, boolean] {
  const canPersist =
    typeof window !== "undefined" && isAuthEnabled() && readToken() !== null;
  const storageKey = `${STORAGE_PREFIX}${key}`;

  const [value, setValueState] = useState<T>(() => {
    if (!canPersist || typeof window === "undefined") return fallback;
    try {
      const raw = window.localStorage.getItem(storageKey);
      return raw === null ? fallback : (JSON.parse(raw) as T);
    } catch {
      return fallback;
    }
  });
  const [loaded, setLoaded] = useState(!canPersist);
  const hydratedRef = useRef(!canPersist);

  const setValue = useCallback(
    (next: T | ((previous: T) => T)) => {
      setValueState((previous) =>
        typeof next === "function" ? (next as (value: T) => T)(previous) : next,
      );
    },
    [],
  );

  useEffect(() => {
    if (!canPersist) return;
    let cancelled = false;
    fetchSettings()
      .then((settings) => {
        if (cancelled) return;
        const raw = settings && typeof settings === "object" ? settings[key] : undefined;
        if (raw !== undefined) {
          try {
            setValueState(JSON.parse(raw) as T);
          } catch {
            // 旧值损坏时保留本地/默认值，不阻断页面
          }
        }
      })
      .catch(() => {
        // 服务端不可用时继续使用本地草稿
      })
      .finally(() => {
        if (cancelled) return;
        hydratedRef.current = true;
        setLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, [canPersist, key]);

  useEffect(() => {
    if (!canPersist || typeof window === "undefined") return;
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(value));
    } catch {
      // 本地存储满或被禁用时不影响当前会话
    }
    if (!hydratedRef.current) return;
    const timer = window.setTimeout(() => {
      void saveSettings({ [key]: JSON.stringify(value) }).catch(() => {
        // 服务端保存失败时保留本地草稿
      });
    }, 450);
    return () => window.clearTimeout(timer);
  }, [canPersist, key, storageKey, value]);

  return [value, setValue, loaded];
}
