// @vitest-environment jsdom
import { App as AntApp } from "antd";
import { configure, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RepositoryListPage } from "./RepositoryListPage";
import type { RepoStatus } from "../api/types";

// `findBy*` 用的是 asyncUtilTimeout（默认 1s），与 vite.config 里的 testTimeout
// 是两个开关。antd Table 在 jsdom 里首屏渲染很重，CI 机器上实测会超过 1 秒，
// 表现为「页面还在加载就去找按钮」而失败——本地却能过。这里放宽到 8 秒。
configure({ asyncUtilTimeout: 8000 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/**
 * 渲染被测页面。
 *
 * 必须包 `<AntApp>`：`modal.confirm` 与 `message` 都从 App 上下文取，
 * 缺了它弹窗根本不会挂到 document 上，测试会以「找不到按钮」的形式失败，
 * 而不是明确告诉你少了 Provider。
 */
function renderPage(props: { onRepositoryRemoved?: (id: number) => void } = {}) {
  return render(
    <AntApp>
      <RepositoryListPage onOpenRiskList={() => {}} {...props} />
    </AntApp>,
  );
}

function repo(id: number, status: RepoStatus, overrides: Record<string, unknown> = {}) {
  return {
    id,
    url: `https://github.com/owner/repo${id}`,
    default_branch: "main",
    max_commits: 2000,
    status,
    commits: status === "DONE" ? 600 : 0,
    high_risk_commits: status === "DONE" ? 223 : 0,
    created_at: "2026-10-16T10:00:00+08:00",
    last_analyzed_at: null,
    ...overrides,
  };
}

function envelope(data: unknown): unknown {
  return { code: 0, message: "ok", data, traceId: "t" };
}

function pageOf(items: unknown[]): unknown {
  return envelope({ total: items.length, page: 1, size: 20, items });
}

interface Call {
  url: string;
  method: string;
}

/**
 * 按「方法 + 路径」路由响应，而不是按调用顺序。
 *
 * 删除流程里列表会再拉一次，顺序取决于删除是否成功；用顺序匹配会让
 * 用例之间互相牵制，改一个分支就要重排整张响应表。
 */
function stubRoutes(routes: {
  list: () => unknown;
  onDelete?: (id: number) => { payload: unknown; ok?: boolean; status?: number };
}): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ url: String(url), method });

    if (method === "DELETE") {
      const id = Number(String(url).split("/").pop());
      const handled = routes.onDelete?.(id) ?? { payload: envelope(null) };
      return Promise.resolve({
        ok: handled.ok ?? true,
        status: handled.status ?? 200,
        json: () => Promise.resolve(handled.payload),
      } as unknown as Response);
    }

    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(routes.list()),
    } as unknown as Response);
  });
  return calls;
}

/**
 * 等待列表真正渲染出来。
 *
 * 页面在 `loading` 为真时只显示「正在加载仓库列表…」，此时表格与操作按钮都不存在。
 * 直接 `findByRole("button")` 相当于赌「一次微任务之内就加载完」，在慢机器上不成立。
 * 显式等加载态消失，失败时也能立刻看出是「没加载完」而不是「按钮名对不上」。
 */
async function waitForTable() {
  await waitFor(() => {
    expect(screen.queryByText(/正在加载仓库列表/)).toBeNull();
  });
}

const DELETE_OK = {
  payload: envelope({
    repository_id: 1,
    url: "https://github.com/owner/repo1",
    removed: { commits: 600, feature_vectors: 598, predictions: 600 },
    work_dir_removed: true,
  }),
};

// ---------------------------------------------------------------- 按钮状态


describe("仓库移除 —— 按钮状态", () => {
  it("已完成的仓库可以点「移除」", async () => {
    stubRoutes({ list: () => pageOf([repo(1, "DONE")]) });
    renderPage();
    await waitForTable();

    const button = (await screen.findByRole("button", { name: "移除" })) as HTMLButtonElement;

    // 这个按钮曾经是硬编码 disabled 的占位，这条用例就是防它退回去
    expect(button.disabled).toBe(false);
  });

  it("分析中的仓库不能移除，并说明原因", async () => {
    stubRoutes({ list: () => pageOf([repo(1, "RUNNING")]) });
    renderPage();
    await waitForTable();

    const button = (await screen.findByRole("button", { name: "移除" })) as HTMLButtonElement;

    expect(button.disabled).toBe(true);
    expect(button.getAttribute("title")).toContain("分析进行中");
  });

  it("失败的仓库也能移除——正是最需要清理的情形", async () => {
    stubRoutes({ list: () => pageOf([repo(1, "FAILED")]) });
    renderPage();
    await waitForTable();

    const button = (await screen.findByRole("button", { name: "移除" })) as HTMLButtonElement;

    expect(button.disabled).toBe(false);
  });
});

// ---------------------------------------------------------------- 二次确认


describe("仓库移除 —— 二次确认", () => {
  it("点击后弹出确认框，写明仓库地址与将被删除的规模", async () => {
    stubRoutes({ list: () => pageOf([repo(1, "DONE")]) });
    renderPage();
    await waitForTable();

    await userEvent.click(await screen.findByRole("button", { name: "移除" }));

    // 不可逆操作必须让用户看清删的是哪个仓库、删多少。
    // 地址与「600 条提交」在表格和概览卡里也各有一份，所以限定在弹窗内查。
    const dialog = within(await screen.findByRole("dialog"));
    expect(dialog.getByText("https://github.com/owner/repo1")).toBeTruthy();
    expect(dialog.getByText(/600 条提交/)).toBeTruthy();
    expect(dialog.getByText(/223 条高风险/)).toBeTruthy();
    expect(dialog.getByRole("button", { name: "确认移除" })).toBeTruthy();
  });

  it("取消后不发起删除请求", async () => {
    const calls = stubRoutes({ list: () => pageOf([repo(1, "DONE")]) });
    renderPage();
    await waitForTable();

    await userEvent.click(await screen.findByRole("button", { name: "移除" }));
    // antd 给两个汉字的按钮文字自动插了空格，按名字精确匹配会找不到
    await userEvent.click(await screen.findByRole("button", { name: /取\s*消/ }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "确认移除" })).toBeNull();
    });
    expect(calls.filter((call) => call.method === "DELETE")).toHaveLength(0);
  });

  it("确认后删除的是被点击的那一行，不是列表第一条", async () => {
    const calls = stubRoutes({
      list: () => pageOf([repo(1, "DONE"), repo(2, "DONE")]),
      onDelete: () => DELETE_OK,
    });
    renderPage();
    await waitForTable();

    const buttons = await screen.findAllByRole("button", { name: "移除" });
    await userEvent.click(buttons[1]);
    await userEvent.click(await screen.findByRole("button", { name: "确认移除" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.method === "DELETE")).toHaveLength(1);
    });
    expect(calls.find((call) => call.method === "DELETE")?.url).toMatch(/\/repositories\/2$/);
  });
});

// ---------------------------------------------------------------- 删除结果


describe("仓库移除 —— 结果处理", () => {
  it("成功后提示删了多少数据，并刷新列表", async () => {
    const calls = stubRoutes({ list: () => pageOf([repo(1, "DONE")]), onDelete: () => DELETE_OK });
    renderPage();
    await waitForTable();

    await userEvent.click(await screen.findByRole("button", { name: "移除" }));
    await userEvent.click(await screen.findByRole("button", { name: "确认移除" }));

    // 只报「删除成功」用户无从核对，必须给出具体条数。
    // 断言整句：概览卡里也有「600 条提交已解析」，只匹配片段会撞上它。
    expect(
      await screen.findByText(/已移除 owner\/repo1，同时清除了 600 条提交/),
    ).toBeTruthy();

    // 删除后要重新拉一次列表，否则被删的行还留在界面上
    await waitFor(() => {
      expect(calls.filter((call) => call.method === "GET").length).toBeGreaterThanOrEqual(2);
    });
  });

  it("成功回调带上被删仓库的 id，供上层清掉选中状态", async () => {
    stubRoutes({ list: () => pageOf([repo(1, "DONE")]), onDelete: () => DELETE_OK });
    const removed: number[] = [];
    renderPage({ onRepositoryRemoved: (id) => removed.push(id) });
    await waitForTable();

    await userEvent.click(await screen.findByRole("button", { name: "移除" }));
    await userEvent.click(await screen.findByRole("button", { name: "确认移除" }));

    await waitFor(() => expect(removed).toEqual([1]));
  });

  it("后端因「正在分析」拒绝时，给出可理解的提示而不是错误码", async () => {
    stubRoutes({
      list: () => pageOf([repo(1, "DONE")]),
      onDelete: () => ({
        payload: {
          code: "REPO_ALREADY_ANALYZING",
          message: "该仓库正在分析中",
          data: null,
          traceId: "t",
        },
        ok: false,
        status: 409,
      }),
    });
    renderPage();
    await waitForTable();

    await userEvent.click(await screen.findByRole("button", { name: "移除" }));
    await userEvent.click(await screen.findByRole("button", { name: "确认移除" }));

    // 状态在点击瞬间变成 RUNNING 是正常竞争，不该吓唬用户
    expect(await screen.findByText(/刚开始分析/)).toBeTruthy();
  });

  it("其它失败给出接口原文，且不回落成通用错误", async () => {
    stubRoutes({
      list: () => pageOf([repo(1, "DONE")]),
      onDelete: () => ({
        payload: { code: "INTERNAL_ERROR", message: "数据库忙", data: null, traceId: "t" },
        ok: false,
        status: 500,
      }),
    });
    renderPage();
    await waitForTable();

    await userEvent.click(await screen.findByRole("button", { name: "移除" }));
    await userEvent.click(await screen.findByRole("button", { name: "确认移除" }));

    expect(await screen.findByText(/移除失败：数据库忙/)).toBeTruthy();
  });
});
