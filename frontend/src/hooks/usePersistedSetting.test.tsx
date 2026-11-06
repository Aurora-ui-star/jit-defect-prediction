// @vitest-environment jsdom
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { usePersistedSetting } from "./usePersistedSetting";

function envelope(data: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: () =>
      Promise.resolve({
        code: 0,
        message: "ok",
        data,
        traceId: "t",
      }),
  } as unknown as Response;
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("usePersistedSetting", () => {
  it("未登录时只使用默认值，不请求服务端", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() =>
      usePersistedSetting("dataset.cleaning_steps", ["dedupe"]),
    );

    expect(result.current[0]).toEqual(["dedupe"]);
    expect(result.current[2]).toBe(true);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("登录后从服务端恢复设置并写回本地草稿", async () => {
    window.localStorage.setItem("jit-token", "valid-token");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        envelope({
          "dataset.cleaning_steps": JSON.stringify(["drop_missing"]),
        }),
      ),
    );

    const { result } = renderHook(() =>
      usePersistedSetting<string[]>("dataset.cleaning_steps", []),
    );

    await waitFor(() => expect(result.current[2]).toBe(true));
    expect(result.current[0]).toEqual(["drop_missing"]);
    expect(
      window.localStorage.getItem("jit-setting:dataset.cleaning_steps"),
    ).toBe(JSON.stringify(["drop_missing"]));
  });

  it("本地修改立即生效，并在防抖后保存到服务端", async () => {
    vi.useFakeTimers();
    window.localStorage.setItem("jit-token", "valid-token");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(envelope({}))
      .mockResolvedValue(envelope({}));
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() =>
      usePersistedSetting("training.train_ratio", 0.8),
    );
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current[2]).toBe(true);

    act(() => result.current[1](0.7));
    expect(result.current[0]).toBe(0.7);
    expect(window.localStorage.getItem("jit-setting:training.train_ratio")).toBe("0.7");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(500);
    });
    const saveCall = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(saveCall).toBeTruthy();
    expect(String(saveCall?.[1]?.body)).toContain('"training.train_ratio":"0.7"');
    vi.useRealTimers();
  });
});
