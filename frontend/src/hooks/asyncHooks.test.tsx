// @vitest-environment jsdom
import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { useAsyncAction } from "./useAsyncAction";
import { useAsyncResource } from "./useAsyncResource";

describe("useAsyncResource", () => {
  it("加载成功后返回数据并结束 loading", async () => {
    const loader = vi.fn().mockResolvedValue({ value: 42 });
    const { result } = renderHook(() => useAsyncResource(loader, [1]));

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toEqual({ value: 42 });
    expect(result.current.error).toBeNull();
  });

  it("失败后保留 ApiError 并可重试", async () => {
    const loader = vi
      .fn()
      .mockRejectedValueOnce(new ApiError("BOOM", "请求失败"))
      .mockResolvedValueOnce({ value: 7 });
    const { result } = renderHook(() => useAsyncResource(loader, [1]));

    await waitFor(() => expect(result.current.error?.code).toBe("BOOM"));
    await act(async () => {
      await result.current.reload();
    });
    await waitFor(() => expect(result.current.data).toEqual({ value: 7 }));
    expect(result.current.error).toBeNull();
  });

  it("卸载后迟到的请求不会写回状态", async () => {
    let resolveLate!: (value: { value: number }) => void;
    const loader = vi.fn(
      () =>
        new Promise<{ value: number }>((resolve) => {
          resolveLate = resolve;
        }),
    );
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const { unmount } = renderHook(() => useAsyncResource(loader, []));

    unmount();
    await act(async () => {
      resolveLate({ value: 99 });
      await Promise.resolve();
    });

    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });
});

describe("useAsyncAction", () => {
  it("成功时返回结果并复位 loading", async () => {
    const action = vi.fn().mockResolvedValue("ok");
    const { result } = renderHook(() => useAsyncAction<[], string>(action));

    let value: string | null = null;
    await act(async () => {
      value = await result.current.run();
    });

    expect(value).toBe("ok");
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("失败时返回 null 并保留错误，可手动 reset", async () => {
    const action = vi.fn().mockRejectedValue(new ApiError("FAIL", "失败"));
    const { result } = renderHook(() => useAsyncAction(action));

    await act(async () => {
      expect(await result.current.run()).toBeNull();
    });
    expect(result.current.error?.code).toBe("FAIL");

    act(() => result.current.reset());
    expect(result.current.error).toBeNull();
  });
});
