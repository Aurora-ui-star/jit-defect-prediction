// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { saveToken } from "./api/auth";

beforeEach(() => {
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

/** 按路径给出响应，并记录所有被请求的路径。 */
function stubFetch(): string[] {
  const paths: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    paths.push(path);
    let data: unknown = null;
    if (path.includes("/health")) {
      data = { status: "ok", database: "ok", version: "0.1.0", app: "jit" };
    } else if (path.includes("/auth/me")) {
      data = { username: "evaluator", display_name: "评审员甲" };
    } else if (path.includes("/auth/login") || path.includes("/auth/register")) {
      data = {
        token: "issued-token",
        user: { username: "evaluator", display_name: "评审员甲" },
      };
    } else if (path.includes("/repositories")) {
      data = { total: 0, page: 1, size: 20, items: [] };
    }
    const response = {
      ok: true,
      status: 200,
      json: () => Promise.resolve({ code: 0, message: "ok", data, traceId: "t" }),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return paths;
}

describe("登录开关", () => {
  it("显式关闭时不拦截、不请求当前用户", async () => {
    // 必须显式写 false：默认已改为「未配置=启用」，因为后端强制登录后
    // 「不启用」等同于「全站 401」
    vi.stubEnv("VITE_AUTH_ENABLED", "false");
    const paths = stubFetch();

    render(<App />);

    // 外壳照常渲染，页面可直接使用
    expect(await screen.findByRole("navigation", { name: "主导航" })).toBeTruthy();
    expect(screen.queryByRole("form", { name: "登录表单" })).toBeNull();
    await waitFor(() => expect(paths.some((p) => p.includes("/auth/me"))).toBe(false));
  });

  it("开启且无令牌时停在登录页", async () => {
    vi.stubEnv("VITE_AUTH_ENABLED", "true");
    stubFetch();

    render(<App />);

    expect(await screen.findByRole("form", { name: "登录表单" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "主导航" })).toBeNull();
  });

  it("开启且令牌有效时直接进入控制台", async () => {
    vi.stubEnv("VITE_AUTH_ENABLED", "true");
    saveToken("valid-token");
    stubFetch();

    render(<App />);

    expect(await screen.findByRole("navigation", { name: "主导航" })).toBeTruthy();
    expect(screen.queryByRole("form", { name: "登录表单" })).toBeNull();
  });

  it("开启时登录成功后进入控制台", async () => {
    vi.stubEnv("VITE_AUTH_ENABLED", "true");
    stubFetch();

    render(<App />);

    await userEvent.type(await screen.findByLabelText("用户名"), "evaluator");
    await userEvent.type(screen.getByLabelText("密码"), "secret-123");
    await userEvent.click(screen.getByRole("button", { name: "登录" }));

    expect(await screen.findByRole("navigation", { name: "主导航" })).toBeTruthy();
    expect(window.localStorage.getItem("jit-token")).toBeTruthy();
  });
});
