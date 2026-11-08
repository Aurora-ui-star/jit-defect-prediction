// @vitest-environment jsdom
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useConsolePreferences } from "./preferences";

function envelope(data: unknown, ok = true): Response {
  return {
    ok,
    status: ok ? 200 : 500,
    json: () =>
      Promise.resolve({
        code: ok ? 0 : "INTERNAL_ERROR",
        message: ok ? "ok" : "settings unavailable",
        data,
        traceId: "t",
      }),
  } as unknown as Response;
}

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.dataset.theme = "light";
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useConsolePreferences", () => {
  it("未启用登录时只读取本地偏好，不请求服务端", async () => {
    window.localStorage.setItem("jit-theme", "dark");
    window.localStorage.setItem("jit-sidebar-collapsed", "true");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useConsolePreferences({ enabled: false }));

    await waitFor(() => expect(result.current.ready).toBe(true));
    expect(result.current.themeMode).toBe("dark");
    expect(result.current.sidebarCollapsed).toBe(true);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("服务端偏好优先生效", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        envelope({
          theme: "dark",
          sidebar_collapsed: "true",
          last_repository: "17",
        }),
      ),
    );

    const { result } = renderHook(() => useConsolePreferences({ enabled: true }));

    await waitFor(() => expect(result.current.ready).toBe(true));
    expect(result.current.themeMode).toBe("dark");
    expect(result.current.sidebarCollapsed).toBe(true);
    expect(result.current.lastRepositoryId).toBe(17);
    expect(result.current.settingsUnavailable).toBe(false);
  });

  it("设置接口失败时回落到本地状态并标记不可用", async () => {
    window.localStorage.setItem("jit-theme", "dark");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(envelope(null, false)));

    const { result } = renderHook(() => useConsolePreferences({ enabled: true }));

    await waitFor(() => expect(result.current.ready).toBe(true));
    expect(result.current.themeMode).toBe("dark");
    expect(result.current.settingsUnavailable).toBe(true);
  });

  it("切换主题与侧栏会立即写入本地存储", async () => {
    const { result } = renderHook(() => useConsolePreferences({ enabled: false }));

    act(() => {
      result.current.setThemeMode("dark");
      result.current.setSidebarCollapsed(true);
    });

    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("jit-theme")).toBe("dark");
    expect(window.localStorage.getItem("jit-sidebar-collapsed")).toBe("true");
  });
});
