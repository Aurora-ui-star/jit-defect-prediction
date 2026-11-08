import { useCallback, useEffect, useRef, useState } from "react";

import { fetchSettings, saveSettings } from "../api/auth";

const THEME_KEY = "jit-theme";
const SIDEBAR_KEY = "jit-sidebar-collapsed";
const LAST_REPO_KEY = "jit-last-repo";

export type ThemeMode = "light" | "dark";

function readLocalTheme(): ThemeMode {
  if (typeof window === "undefined") return "light";
  return window.localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
}

function readLocalCollapsed(): boolean {
  if (typeof window === "undefined") return false;
  return window.localStorage.getItem(SIDEBAR_KEY) === "true";
}

function readLocalLastRepository(): number | null {
  if (typeof window === "undefined") return null;
  const parsed = Number(window.localStorage.getItem(LAST_REPO_KEY));
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function parseLastRepository(settings: Record<string, string>): number | null {
  const parsed = Number(settings.last_repository);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

interface UseConsolePreferencesOptions {
  /** 登录关闭或尚未登录时不访问服务端设置，只使用本地偏好。 */
  enabled: boolean;
}

export interface ConsolePreferences {
  themeMode: ThemeMode;
  sidebarCollapsed: boolean;
  lastRepositoryId: number | null;
  ready: boolean;
  settingsUnavailable: boolean;
  setThemeMode: (mode: ThemeMode) => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  rememberRepository: (repositoryId: number | null) => void;
}

/**
 * 工作台偏好：URL 负责业务筛选，这里只负责界面偏好。
 *
 * 优先级为 服务端设置 > 本地设置 > 默认值；业务页面中的显式 URL 参数不经过这里，
 * 因而不会被个人偏好覆盖。设置接口失败时保留本地能力，不阻断页面。
 */
export function useConsolePreferences({
  enabled,
}: UseConsolePreferencesOptions): ConsolePreferences {
  const [themeMode, setThemeMode] = useState<ThemeMode>(readLocalTheme);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(readLocalCollapsed);
  const [lastRepositoryId, setLastRepositoryId] = useState<number | null>(
    readLocalLastRepository,
  );
  const [ready, setReady] = useState(!enabled);
  const [settingsUnavailable, setSettingsUnavailable] = useState(false);
  const hydratedRef = useRef(!enabled);

  useEffect(() => {
    if (!enabled) {
      hydratedRef.current = true;
      setReady(true);
      setSettingsUnavailable(false);
      return;
    }

    let cancelled = false;
    hydratedRef.current = false;
    setReady(false);
    fetchSettings()
      .then((settings) => {
        if (cancelled) return;
        if (settings && typeof settings === "object") {
          if (settings.theme === "dark" || settings.theme === "light") {
            setThemeMode(settings.theme);
          }
          if (settings.sidebar_collapsed === "true") setSidebarCollapsed(true);
          if (settings.sidebar_collapsed === "false") setSidebarCollapsed(false);
          const lastRepo = parseLastRepository(settings);
          if (lastRepo !== null) setLastRepositoryId(lastRepo);
        }
        setSettingsUnavailable(false);
      })
      .catch(() => {
        if (!cancelled) setSettingsUnavailable(true);
      })
      .finally(() => {
        if (cancelled) return;
        hydratedRef.current = true;
        setReady(true);
      });

    return () => {
      cancelled = true;
    };
  }, [enabled]);

  useEffect(() => {
    if (typeof document === "undefined") return;
    document.documentElement.dataset.theme = themeMode;
    document.documentElement.style.colorScheme = themeMode;
    window.localStorage.setItem(THEME_KEY, themeMode);
  }, [themeMode]);

  useEffect(() => {
    window.localStorage.setItem(SIDEBAR_KEY, String(sidebarCollapsed));
  }, [sidebarCollapsed]);

  useEffect(() => {
    if (lastRepositoryId === null) {
      window.localStorage.removeItem(LAST_REPO_KEY);
    } else {
      window.localStorage.setItem(LAST_REPO_KEY, String(lastRepositoryId));
    }
  }, [lastRepositoryId]);

  // 合并保存；防抖避免连续切换主题或打开多个仓库时产生一串写请求。
  useEffect(() => {
    if (!enabled || !ready || !hydratedRef.current) return;
    const timer = window.setTimeout(() => {
      void saveSettings({
        theme: themeMode,
        sidebar_collapsed: String(sidebarCollapsed),
        ...(lastRepositoryId === null
          ? {}
          : { last_repository: String(lastRepositoryId) }),
      }).catch(() => {
        setSettingsUnavailable(true);
      });
    }, 450);
    return () => window.clearTimeout(timer);
  }, [enabled, ready, themeMode, sidebarCollapsed, lastRepositoryId]);

  const rememberRepository = useCallback((repositoryId: number | null) => {
    setLastRepositoryId(repositoryId);
  }, []);

  return {
    themeMode,
    sidebarCollapsed,
    lastRepositoryId,
    ready,
    settingsUnavailable,
    setThemeMode,
    setSidebarCollapsed,
    rememberRepository,
  };
}
