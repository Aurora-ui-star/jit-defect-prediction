// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  UNAUTHORIZED_EVENT,
  clearToken,
  isAuthEnabled,
  readToken,
  saveToken,
} from "./auth";
import { ApiError, apiGet } from "./client";

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

/** 造一个可断言请求头的 fetch 桩。 */
function stubFetch(payload: unknown, init: RequestInit & { ok?: boolean; status?: number } = {}) {
  const calls: { url: string; headers: Record<string, string> }[] = [];
  vi.stubGlobal("fetch", (url: string, options: RequestInit = {}) => {
    calls.push({ url: String(url), headers: (options.headers ?? {}) as Record<string, string> });
    const response = {
      ok: init.ok ?? true,
      status: init.status ?? 200,
      json: () => Promise.resolve(payload),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return calls;
}

describe("令牌存取", () => {
  it("保存后能读回，清除后为空", () => {
    saveToken("t-123");
    expect(readToken()).toBe("t-123");

    clearToken();
    expect(readToken()).toBeNull();
  });
});

describe("登录开关", () => {
  it("未配置时默认启用：新克隆没有 .env，也必须能进控制台", () => {
    // 后端强制登录后，「未配置」不能理解为「不校验」，
    // 否则每个请求 401、且连登录页都不渲染，用户没有自救路径
    expect(isAuthEnabled()).toBe(true);
  });

  it("显式配置为 false 时才关闭", () => {
    vi.stubEnv("VITE_AUTH_ENABLED", "false");
    expect(isAuthEnabled()).toBe(false);
  });

  it("配置为 true 时开启", () => {
    vi.stubEnv("VITE_AUTH_ENABLED", "true");
    expect(isAuthEnabled()).toBe(true);
  });
});

describe("客户端携带令牌", () => {
  it("有令牌时请求头带 Bearer", async () => {
    saveToken("abc");
    const calls = stubFetch({ code: 0, message: "ok", data: { ok: true }, traceId: "t" });

    await apiGet("/health");

    expect(calls[0].headers.Authorization).toBe("Bearer abc");
  });

  it("无令牌时不带 Authorization 头", async () => {
    const calls = stubFetch({ code: 0, message: "ok", data: null, traceId: "t" });

    await apiGet("/health");

    expect(calls[0].headers.Authorization).toBeUndefined();
  });
});

describe("401 处理", () => {
  it("收到 401 时清掉令牌并广播", async () => {
    saveToken("expired");
    stubFetch(
      { code: "UNAUTHORIZED", message: "未登录", data: null, traceId: "t" },
      { ok: false, status: 401 },
    );
    const onUnauthorized = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);

    await expect(apiGet("/repositories")).rejects.toBeInstanceOf(ApiError);

    expect(readToken()).toBeNull();
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
    window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  });

  it("非 401 的业务错误不清令牌", async () => {
    saveToken("keep-me");
    stubFetch(
      { code: "COMMIT_NOT_FOUND", message: "提交不存在", data: null, traceId: "t" },
      { ok: false, status: 404 },
    );

    await expect(apiGet("/commits/x")).rejects.toBeInstanceOf(ApiError);

    expect(readToken()).toBe("keep-me");
  });
});
