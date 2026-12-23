// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RepositoryListPage } from "./RepositoryListPage";
import { POLL_INTERVAL_MS, POLL_MAX_TIMES } from "../utils/repositories";
import type { RepoStatus } from "../api/types";
import { renderWithState } from "../test/consoleTestUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/**
 * 捕获组件注册的轮询定时器，返回已注册的回调列表。
 *
 * 不用假定时器：组件里是「fetch 的 promise 链 + setInterval」，假定时器推进时
 * 难以确定性地冲干净整条微任务链；直接拿到回调手动触发更稳。
 *
 * 只收集延迟等于 POLL_INTERVAL_MS 的定时器——`waitFor` 内部也用 setInterval
 * 轮询断言，不过滤会把它自己的回调一起收进来。
 */
function captureIntervals(): Array<() => void> {
  const callbacks: Array<() => void> = [];
  vi.spyOn(window, "setInterval").mockImplementation(((
    fn: TimerHandler,
    delay?: number,
  ): number => {
    if (delay === POLL_INTERVAL_MS) callbacks.push(fn as () => void);
    return callbacks.length + 10000;
  }) as unknown as typeof window.setInterval);
  vi.spyOn(window, "clearInterval").mockImplementation(() => {});
  return callbacks;
}

interface Call {
  url: string;
  method: string;
  body: unknown;
}

/** 造一个仓库对象。 */
function repo(id: number, status: RepoStatus, overrides: Record<string, unknown> = {}) {
  return {
    id,
    url: `https://github.com/owner/repo${id}`,
    default_branch: "main",
    max_commits: 2000,
    status,
    commits: status === "DONE" ? 3 : 0,
    high_risk_commits: status === "DONE" ? 2 : 0,
    created_at: "2026-10-16T10:00:00+08:00",
    last_analyzed_at: null,
    ...overrides,
  };
}

function envelope(data: unknown): unknown {
  return { code: 0, message: "ok", data, traceId: "t" };
}

function page(items: unknown[]): unknown {
  return envelope({ total: items.length, page: 1, size: 20, items });
}

/**
 * 替换全局 fetch。
 * responses 按顺序依次用于每次请求；用完后重复最后一个。
 *
 * `/models` 走单独的固定应答，不占用 responses 队列：
 * 分析状态列的全流程进度需要读模型数量，这个请求与本文件要验证的
 * 「仓库列表按顺序返回」是两条独立的链路，混在同一个队列里会让
 * 轮询用例的第二个响应被模型请求吃掉，测试随即错位。
 */
function stubFetch(responses: Array<{ payload: unknown; ok?: boolean; status?: number }>): Call[] {
  const calls: Call[] = [];
  let index = 0;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    if (String(url).includes("/models")) {
      calls.push({ url: String(url), method: init?.method ?? "GET", body: undefined });
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(envelope({ total: 0, items: [] })),
      } as unknown as Response);
    }
    const current = responses[Math.min(index, responses.length - 1)];
    index += 1;
    calls.push({
      url: String(url),
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    const response = {
      ok: current.ok ?? true,
      status: current.status ?? 200,
      // 深拷贝：真实 fetch 每次都返回新对象，若复用同一引用，
      // setItems 会因 Object.is 相等而跳过更新，依赖 items 的 effect 不重建，
      // 轮询用例就测不到「每次刷新重新注册定时器」的行为。
      json: () => Promise.resolve(structuredClone(current.payload)),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return calls;
}

describe("RepositoryListPage —— 列表展示", () => {
  it("加载后渲染仓库及其状态标签", async () => {
    stubFetch([{ payload: page([repo(1, "DONE"), repo(2, "RUNNING")]) }]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("https://github.com/owner/repo1")).toBeTruthy();
    expect(screen.getByText("已完成")).toBeTruthy();
    expect(screen.getByText("解析中")).toBeTruthy();
  });

  it("仓库页不再重复展示数据集导入入口", async () => {
    stubFetch([{ payload: page([repo(1, "DONE")]) }]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("已接入仓库")).toBeTruthy();
    expect(screen.queryByText("公开数据集")).toBeNull();
    expect(screen.queryByText("CSV 样本上传")).toBeNull();
  });

  it("加载中显示提示", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    renderWithState(<RepositoryListPage />);
    expect(screen.getByText(/正在加载仓库列表/)).toBeTruthy();
  });

  it("无仓库时提示如何开始", async () => {
    stubFetch([{ payload: page([]) }]);
    renderWithState(<RepositoryListPage />);
    expect(await screen.findByText(/还没有接入任何仓库/)).toBeTruthy();
  });

  it("加载失败时给出错误提示而不是空白", async () => {
    stubFetch([{ payload: envelope(null), ok: false, status: 500 }]);
    renderWithState(<RepositoryListPage />);
    expect(await screen.findByText(/加载失败/)).toBeTruthy();
  });

  it("只有已完成的仓库可进入风险列表", async () => {
    stubFetch([{ payload: page([repo(1, "DONE"), repo(2, "QUEUED")]) }]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText("https://github.com/owner/repo1");

    const rows = screen.getAllByRole("row").slice(1);
    const doneButton = within(rows[0]).getByText("查看提交").closest("button");
    const queuedButton = within(rows[1]).getByText("查看提交").closest("button");
    expect(doneButton?.hasAttribute("disabled")).toBe(false);
    expect(queuedButton?.hasAttribute("disabled")).toBe(true);
  });

  it("点击已完成仓库直接切到该仓库的风险列表", async () => {
    stubFetch([{ payload: page([repo(7, "DONE")]) }]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText("https://github.com/owner/repo7");

    fireEvent.click(screen.getByText("查看提交"));

    const params = new URLSearchParams(window.location.search);
    expect(params.get("view")).toBe("risks");
    expect(params.get("repo")).toBe("7");
  });
});

describe("RepositoryListPage —— 进度轮询（任务 8.1 的核心验收点）", () => {
  it("有未完成仓库时定时刷新，状态可自动从 QUEUED 变为 DONE", async () => {
    const callbacks = captureIntervals();
    stubFetch([
      { payload: page([repo(1, "QUEUED")]) },
      { payload: page([repo(1, "RUNNING")]) },
      { payload: page([repo(1, "DONE")]) },
    ]);
    renderWithState(<RepositoryListPage />);

    // 首次加载：QUEUED，并注册了轮询
    expect(await screen.findByText("排队中")).toBeTruthy();
    expect(screen.getByText(/1 个解析中/)).toBeTruthy();
    await waitFor(() => expect(callbacks).toHaveLength(1));

    // 触发一轮：RUNNING，仍继续轮询
    callbacks[0]();
    expect(await screen.findByText("解析中")).toBeTruthy();
    await waitFor(() => expect(callbacks).toHaveLength(2));

    // 再触发一轮：DONE
    callbacks[1]();
    expect(await screen.findByText("已完成")).toBeTruthy();

    // 终态后不再提示轮询，也不再注册新的定时器
    expect(screen.queryByText(/正在解析/)).toBeNull();
    expect(callbacks).toHaveLength(2);
  });

  it("全部进入终态后停止轮询，不再注册定时器", async () => {
    const callbacks = captureIntervals();
    const calls = stubFetch([{ payload: page([repo(1, "DONE"), repo(2, "FAILED")]) }]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("已完成")).toBeTruthy();
    const callsAfterLoad = calls.length;

    // 全为终态：从始至终没有注册过定时器
    expect(callbacks).toHaveLength(0);
    expect(calls.length).toBe(callsAfterLoad);
  });

  it("列表为空时不轮询", async () => {
    const callbacks = captureIntervals();
    stubFetch([{ payload: page([]) }]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText(/还没有接入任何仓库/)).toBeTruthy();
    expect(callbacks).toHaveLength(0);
  });

  it("全部失败时不轮询，但新接入仓库后重新开始轮询", async () => {
    const callbacks = captureIntervals();
    stubFetch([
      { payload: page([repo(1, "FAILED")]) },
      { payload: envelope(repo(2, "QUEUED")) },
      { payload: page([repo(1, "FAILED"), repo(2, "QUEUED")]) },
    ]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("失败")).toBeTruthy();
    expect(callbacks).toHaveLength(0);

    // 接入一个新仓库后，列表里出现 QUEUED 项，应重新注册定时器
    fireEvent.change(screen.getByLabelText("仓库地址"), {
      target: { value: "https://github.com/owner/new" },
    });
    fireEvent.click(screen.getByText("开始分析"));

    expect(await screen.findByText("排队中")).toBeTruthy();
    expect(callbacks).toHaveLength(1);
  });

  it("卸载后不再轮询，避免在已卸载组件上回写状态", async () => {
    const callbacks = captureIntervals();
    stubFetch([{ payload: page([repo(1, "QUEUED")]) }]);
    const { unmount } = renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("排队中")).toBeTruthy();
    expect(callbacks).toHaveLength(1);

    unmount();
    expect(window.clearInterval).toHaveBeenCalled();
  });

  it("轮询达到时长上限后停止，并提示可手动刷新", async () => {
    // 仓库永久停在 QUEUED：终止条件「全部终态」永不成立，
    // 没有上限时组件会一直每 2 秒请求一次（BUG-03）。
    const callbacks = captureIntervals();
    const calls = stubFetch([{ payload: page([repo(1, "QUEUED")]) }]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("排队中")).toBeTruthy();
    const callsAfterLoad = calls.length;

    // 这里不能用 waitFor：它内部也用 setInterval 轮询断言，而 setInterval 已被
    // 替换掉，等到上限次数时它会先超时。用 setTimeout 冲微任务链（未被替换）。
    const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

    // 每触发一次都会重新注册定时器，所以始终取最新注册的那个回调
    for (let i = 0; i < POLL_MAX_TIMES; i += 1) {
      callbacks[callbacks.length - 1]();
      await flush();
      await flush();
    }

    // 到上限后：不再注册定时器，也不再发起请求
    expect(callbacks).toHaveLength(POLL_MAX_TIMES);
    expect(calls.length).toBe(callsAfterLoad + POLL_MAX_TIMES - 1);

    // 提示改为「自动刷新已停止」，引导用户手动刷新
    expect(screen.getByText(/自动刷新已停止/)).toBeTruthy();
  });

  it("手动刷新后重新开始轮询", async () => {
    const callbacks = captureIntervals();
    stubFetch([{ payload: page([repo(1, "QUEUED")]) }]);
    renderWithState(<RepositoryListPage />);

    expect(await screen.findByText("排队中")).toBeTruthy();
    const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

    for (let i = 0; i < POLL_MAX_TIMES; i += 1) {
      callbacks[callbacks.length - 1]();
      await flush();
      await flush();
    }
    const afterCap = callbacks.length;
    expect(screen.getByText(/自动刷新已停止/)).toBeTruthy();

    // 手动点「刷新列表」：重置计数，重新注册定时器并恢复自动刷新提示。
    // 注册次数可能不止一次（setPollStopped 与 setItems 各触发一轮渲染），
    // 这里只断言「确实重新注册了」，不锁死具体条数。
    fireEvent.click(screen.getByText("刷新列表"));
    await flush();
    await flush();

    expect(callbacks.length).toBeGreaterThan(afterCap);
    expect(screen.getByText(/每 2 秒自动刷新/)).toBeTruthy();
  });
});

describe("RepositoryListPage —— 接入表单", () => {
  it("先用本地校验拦住非法输入，不发请求", async () => {
    const calls = stubFetch([{ payload: page([]) }]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText(/还没有接入任何仓库/);
    const callsAfterLoad = calls.length;

    fireEvent.change(screen.getByLabelText("仓库地址"), { target: { value: "not-a-url" } });
    fireEvent.click(screen.getByText("开始分析"));

    expect(await screen.findByText(/需以 http:\/\/ 或 https:\/\//)).toBeTruthy();
    expect(calls.length).toBe(callsAfterLoad);
  });

  it("校验通过后 POST 创建，并重新拉取列表", async () => {
    const calls = stubFetch([
      { payload: page([]) },
      { payload: envelope(repo(9, "QUEUED")) },
      { payload: page([repo(9, "QUEUED")]) },
    ]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText(/还没有接入任何仓库/);

    fireEvent.change(screen.getByLabelText("仓库地址"), {
      target: { value: "https://github.com/owner/new" },
    });
    fireEvent.change(screen.getByLabelText("提交数上限"), { target: { value: "500" } });
    fireEvent.click(screen.getByText("开始分析"));

    await waitFor(() => expect(screen.getByText("https://github.com/owner/repo9")).toBeTruthy());
    const post = calls.find((c) => c.method === "POST");
    expect(post?.url).toBe("/api/v1/repositories");
    expect(post?.body).toEqual({
      url: "https://github.com/owner/new",
      max_commits: 500,
      // 特征集跟着接入表单一起提交，后端据此固定这个仓库的训练口径
      feature_sets: ["kamei14"],
      // 未打开「跳过缺陷标注」时显式提交 false
      skip_labeling: false,
    });
  });

  it("提交数上限留空时不写死默认值，交给后端决定", async () => {
    const calls = stubFetch([
      { payload: page([]) },
      { payload: envelope(repo(9, "QUEUED")) },
      { payload: page([]) },
    ]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText(/还没有接入任何仓库/);

    fireEvent.change(screen.getByLabelText("仓库地址"), { target: { value: "https://a.com/b" } });
    fireEvent.click(screen.getByText("开始分析"));

    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({
      url: "https://a.com/b",
      max_commits: undefined,
      feature_sets: ["kamei14"],
      skip_labeling: false,
    });
  });

  it("后端的 INVALID_URL 映射到地址字段", async () => {
    stubFetch([{ payload: page([]) }, { payload: { code: "INVALID_URL", message: "仓库地址格式非法", data: null, traceId: "t" }, ok: false, status: 400 }]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText(/还没有接入任何仓库/);

    fireEvent.change(screen.getByLabelText("仓库地址"), { target: { value: "https://a.com/b" } });
    fireEvent.click(screen.getByText("开始分析"));

    expect(await screen.findByText("仓库地址格式非法")).toBeTruthy();
  });

  it("后端的 MAX_COMMITS_OUT_OF_RANGE 映射到上限字段", async () => {
    stubFetch([
      { payload: page([]) },
      {
        payload: { code: "MAX_COMMITS_OUT_OF_RANGE", message: "提交数上限超出区间", data: null, traceId: "t" },
        ok: false,
        status: 400,
      },
    ]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText(/还没有接入任何仓库/);

    fireEvent.change(screen.getByLabelText("仓库地址"), { target: { value: "https://a.com/b" } });
    fireEvent.change(screen.getByLabelText("提交数上限"), { target: { value: "200" } });
    fireEvent.click(screen.getByText("开始分析"));

    expect(await screen.findByText("提交数上限超出区间")).toBeTruthy();
  });

  it("其它错误码作为整体提示展示", async () => {
    stubFetch([
      { payload: page([]) },
      {
        payload: { code: "REPO_UNREACHABLE", message: "仓库无法访问", data: null, traceId: "t" },
        ok: false,
        status: 502,
      },
    ]);
    renderWithState(<RepositoryListPage />);
    await screen.findByText(/还没有接入任何仓库/);

    fireEvent.change(screen.getByLabelText("仓库地址"), { target: { value: "https://a.com/b" } });
    fireEvent.click(screen.getByText("开始分析"));

    expect(await screen.findByText("仓库无法访问")).toBeTruthy();
  });

  it("分析状态列给出该仓库的全流程进度，而不是全站同一个数字", async () => {
    vi.stubGlobal("fetch", (url: string) => {
      const target = String(url);
      let payload: unknown;
      if (target.includes("/models")) {
        payload = envelope({
          total: 1,
          items: [
            {
              id: 9,
              name: "logistic-1-abc",
              model_type: "logistic",
              feature_set: "kamei14",
              trained_at: "2026-11-20T10:00:00+00:00",
              auc: 0.83,
              f1: 0.5,
              precision: 0.5,
              recall: 0.5,
              mcc: 0.3,
              recall_at_20pct_loc: 0.4,
              popt: 0.3,
              threshold: 0.5,
              is_active: true,
              repository_id: 1,
            },
          ],
        });
      } else if (target.includes("/label-stats")) {
        payload = envelope({ granularity: "year", buckets: [] });
      } else {
        // 一个已完成、有样本的仓库：接入/解析/样本 三步都达成
        payload = page([repo(1, "DONE")]);
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(payload),
      } as unknown as Response);
    });

    renderWithState(<RepositoryListPage />);

    // 分析进度不再是侧栏的一根总条，而是跟着每一行走。
    // 只看接入/解析/样本三步：解析完成即有样本就是满格，
    // 不再等训练和预测（那两件是用户在别的页面主动做的事）。
    const flow = await screen.findByLabelText(/^分析进度/);
    expect(flow.getAttribute("aria-valuenow")).toBe("100");
  });

  it("解析中的仓库可以停止分析，已完成的行不显示停止按钮", async () => {
    vi.stubGlobal("fetch", (url: string) => {
      const target = String(url);
      const payload = target.includes("/models")
        ? envelope({ total: 0, items: [] })
        : target.includes("/label-stats")
          ? envelope({ granularity: "year", buckets: [] })
          : page([repo(1, "DONE"), repo(2, "RUNNING")]);
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(payload),
      } as unknown as Response);
    });

    renderWithState(<RepositoryListPage />);

    await screen.findByText("https://github.com/owner/repo1");
    // 两行里只有解析中的那一行有「停止」
    const stopButtons = await screen.findAllByRole("button", { name: "停止" });
    expect(stopButtons).toHaveLength(1);
  });

  it("仓库页展示按年正例率折线", async () => {
    vi.stubGlobal("fetch", (url: string) => {
      const target = String(url);
      const payload = target.includes("/label-stats")
        ? envelope({
            granularity: "year",
            buckets: [
              { period: "2024", total: 10, labeled: 8, defects: 2, positive_rate: 0.25 },
              { period: "2025", total: 12, labeled: 10, defects: 3, positive_rate: 0.3 },
            ],
          })
        : page([repo(1, "DONE")]);
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(payload),
      } as unknown as Response);
    });

    renderWithState(<RepositoryListPage />);

    expect(await screen.findByLabelText("2024 正例率 25.0%")).toBeTruthy();
  });
});

describe("RepositoryListPage —— 特征集口径", () => {
  it("仓库表格展示接入时选择的特征集", async () => {
    stubFetch([
      {
        payload: page([
          repo(1, "DONE", { feature_sets: ["kamei14", "semantic"] }),
          repo(2, "DONE", { feature_sets: ["semantic"] }),
          repo(3, "DONE"),
        ]),
      },
    ]);
    renderWithState(<RepositoryListPage />);

    await screen.findByText("https://github.com/owner/repo1");
    const first = screen.getByText("https://github.com/owner/repo1").closest("tr");
    const second = screen.getByText("https://github.com/owner/repo2").closest("tr");
    const third = screen.getByText("https://github.com/owner/repo3").closest("tr");
    expect(within(first as HTMLElement).getByText("Kamei 14 维 / 代码语义")).toBeTruthy();
    expect(within(second as HTMLElement).getByText("代码语义")).toBeTruthy();
    // 缺失 feature_sets 的老仓库按默认的 kamei14 展示
    expect(within(third as HTMLElement).getByText("Kamei 14 维")).toBeTruthy();
  });

  it("同步请求带上仓库当前特征集，不覆盖接入口径", async () => {
    const calls = stubFetch([
      {
        payload: page([repo(1, "DONE", { feature_sets: ["kamei14", "semantic"] })]),
      },
      {
        payload: envelope(
          repo(1, "DONE", { feature_sets: ["kamei14", "semantic"] }),
        ),
      },
      {
        payload: page([repo(1, "DONE", { feature_sets: ["kamei14", "semantic"] })]),
      },
    ]);
    renderWithState(<RepositoryListPage />);

    await screen.findByText("https://github.com/owner/repo1");
    fireEvent.click(screen.getByRole("button", { name: "同步" }));

    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.method === "POST" &&
            (call.body as { feature_sets?: string[] } | undefined)?.feature_sets?.join(",") ===
              "kamei14,semantic",
        ),
      ).toBe(true),
    );
  });
});
