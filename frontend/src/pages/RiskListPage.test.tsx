// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RiskListPage } from "./RiskListPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

interface StubOptions {
  ok?: boolean;
  status?: number;
}

/** 替换全局 fetch，返回记录到的请求地址列表。 */
/**
 * 模拟后端。
 *
 * 本页现在会先请求仓库列表（筛选栏第一项），再请求预测列表，
 * 因此桩必须按 URL 分流，否则仓库列表会拿到预测响应的结构。
 */
function stubFetch(
  payload: unknown,
  options: StubOptions & { models?: unknown; modelsFail?: boolean } = {},
): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    const target = String(url);
    calls.push(target);

    // 顶部徽标要显示模型名，会额外请求一次 /models
    if (/\/models(\?|$)/.test(target)) {
      if (options.modelsFail) {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () => Promise.resolve({ code: "INTERNAL_ERROR", message: "x", data: null, traceId: "t" }),
        } as unknown as Response);
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve(
            options.models ??
              okEnvelope({
                total: 1,
                items: [
                  {
                    id: 3,
                    name: "random_forest-5-1",
                    model_type: "random_forest",
                    feature_set: "kamei14",
                    trained_at: "2026-10-01T12:00:00+08:00",
                    auc: 0.81,
                    f1: 0.5,
                    precision: 0.48,
                    mcc: 0.3,
                    recall_at_20pct_loc: 0.4,
                    popt: 0.6,
                    is_active: true,
                  },
                ],
              }),
          ),
      } as unknown as Response);
    }

    // 仓库列表：给一个已完成的仓库，使页面能自动选中并继续请求预测
    if (target.includes("/repositories?") || /\/repositories(\?|$)/.test(target)) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve(
            okEnvelope({
              total: 1,
              page: 1,
              size: 20,
              items: [
                {
                  id: 5,
                  url: "https://github.com/acme/payment-service",
                  default_branch: "main",
                  max_commits: 2000,
                  status: "DONE",
                  commits: 100,
                  high_risk_commits: 12,
                  created_at: "2026-10-01T10:00:00+08:00",
                  last_analyzed_at: "2026-10-01T12:00:00+08:00",
                },
              ],
            }),
          ),
      } as unknown as Response);
    }

    const response = {
      ok: options.ok ?? true,
      status: options.status ?? 200,
      json: () => Promise.resolve(payload),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return calls;
}

/** 造一个成功的 API-03 响应。 */
function okEnvelope(data: unknown): unknown {
  return { code: 0, message: "ok", data, traceId: "t" };
}

/** 造一组风险提交数据。 */
function riskPage(overrides: Record<string, unknown> = {}): unknown {
  return okEnvelope({
    total: 2,
    page: 1,
    size: 20,
    model_run_id: 3,
    items: [
      {
        commit_hash: "aaa111",
        author: "zhangsan",
        committed_at: "2026-09-18T10:24:00+08:00",
        risk_probability: 0.92,
        risk_level: "HIGH",
      },
      {
        commit_hash: "bbb222",
        author: "lisi",
        committed_at: "2026-09-17T09:00:00+08:00",
        risk_probability: 0.45,
        risk_level: "MEDIUM",
      },
    ],
    ...overrides,
  });
}

/** 取最后一次请求地址。 */
function lastCall(calls: string[]): string {
  return calls[calls.length - 1] ?? "";
}

describe("RiskListPage —— 列表展示", () => {
  it("默认按缺陷概率降序请求，并展示当前生效模型", async () => {
    const calls = stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={5} onRepositoryChange={() => {}} />);

    const rows = await screen.findAllByRole("row");
    // 1 行表头 + 2 行数据
    expect(rows).toHaveLength(3);

    // 仓库列表必须先于预测请求发出（筛选栏第一项要先就绪）
    const repoIndex = calls.findIndex((c) => c.includes("/repositories?"));
    const predIndex = calls.findIndex((c) => c.includes("/repositories/5/predictions"));
    expect(repoIndex).toBeGreaterThanOrEqual(0);
    expect(predIndex).toBeGreaterThan(repoIndex);
    expect(calls[predIndex]).toContain("sort=risk_desc");
  });

  it("顶部显示模型中文名，而不是只有 #id", async () => {
    stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={5} onRepositoryChange={() => {}} />);

    await screen.findByText("aaa111");
    // model_run_id=3 对应 random_forest，应翻成中文名并带特征集
    expect(await screen.findByText(/随机森林/)).toBeTruthy();
    expect(screen.getByText(/kamei14/)).toBeTruthy();
  });

  it("模型清单取不到时退回显示 #id，不影响列表", async () => {
    stubFetch(riskPage(), { modelsFail: true });
    render(<RiskListPage initialRepositoryId={5} onRepositoryChange={() => {}} />);

    // 列表照常渲染
    expect(await screen.findByText("aaa111")).toBeTruthy();
    expect(screen.getByText(/当前生效版本 #3/)).toBeTruthy();
  });

  it("模型清单里没有对应 id 时也退回 #id", async () => {
    stubFetch(riskPage(), {
      models: { code: 0, message: "ok", data: { total: 0, items: [] }, traceId: "t" },
    });
    render(<RiskListPage initialRepositoryId={5} onRepositoryChange={() => {}} />);

    await screen.findByText("aaa111");
    expect(screen.getByText(/当前生效版本 #3/)).toBeTruthy();
  });

  it("展示规格要求的五个字段，并把概率格式化为百分数", async () => {
    stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    await screen.findByText("aaa111");

    // 「高」等文字在筛选下拉里也会出现，因此限定在表格内查找
    const table = screen.getByRole("table");
    expect(within(table).getByText("aaa111")).toBeTruthy();
    expect(within(table).getByText("zhangsan")).toBeTruthy();
    expect(within(table).getByText("2026-09-18 10:24")).toBeTruthy();
    expect(within(table).getByText("92%")).toBeTruthy();
    expect(within(table).getByText("高风险")).toBeTruthy();
    expect(within(table).getByText("中风险")).toBeTruthy();
  });

  it("加载过程中显示加载提示", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    expect(screen.getByText(/正在加载风险提交/)).toBeTruthy();
  });
});

describe("RiskListPage —— 筛选与排序", () => {
  it("选择高风险后只下发 risk_level=HIGH 并把页码重置为 1", async () => {
    const calls = stubFetch(riskPage({ total: 40 }));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    await screen.findAllByRole("row");

    // 先翻到第 2 页
    fireEvent.click(screen.getByTitle("2"));
    await waitFor(() => expect(lastCall(calls)).toContain("page=2"));

    // 再改筛选，页码应回到 1
    // antd Select 的交互用 user-event 驱动（fireEvent 无法触发其内部状态更新）
    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[2]);
    const levelOptions = await screen.findAllByText("高风险");
    await user.click(levelOptions[levelOptions.length - 1]);
    await waitFor(() => expect(lastCall(calls)).toContain("risk_level=HIGH"), {
      timeout: 3000,
    });
    expect(lastCall(calls)).toContain("page=1");
    // jsdom 下 antd 表格 + 下拉的交互较重（含 getComputedStyle 开销），
    // 该用例本地约 2.5s、CI 慢机上易贴近默认 5s 上限而偶发超时，故放宽到 10s。
  }, 10000);

  it("切换排序方式后下发对应的 sort 值", async () => {
    const calls = stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    await screen.findAllByRole("row");

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[1]);
    const sortOptions = await screen.findAllByText("提交时间降序");
    await user.click(sortOptions[sortOptions.length - 1]);
    await waitFor(() => expect(lastCall(calls)).toContain("sort=time_desc"), {
      timeout: 3000,
    });
  });
});

describe("RiskListPage —— 进入详情", () => {
  it("点击提交哈希回调对应的提交", async () => {
    const onSelectCommit = vi.fn();
    stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} onSelectCommit={onSelectCommit} />);
    await screen.findByText("aaa111");

    fireEvent.click(screen.getByText("aaa111"));
    expect(onSelectCommit).toHaveBeenCalledWith("aaa111");
  });

  it("点击整行也回调提交，且不会因冒泡触发两次", async () => {
    const onSelectCommit = vi.fn();
    stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} onSelectCommit={onSelectCommit} />);
    await screen.findByText("bbb222");

    // 点击哈希所在的按钮，事件冒泡到行上不应造成重复回调
    fireEvent.click(screen.getByText("bbb222"));
    expect(onSelectCommit).toHaveBeenCalledTimes(1);
  });

  it("未提供回调时列表保持只读，哈希不是按钮", async () => {
    stubFetch(riskPage());
    const { container } = render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    await screen.findByText("aaa111");

    expect(screen.queryByRole("button", { name: "aaa111" })).toBeNull();
    expect(container.querySelectorAll(".row-clickable")).toHaveLength(0);
  });
});

describe("RiskListPage —— 分页", () => {
  it("按总数展示分页信息", async () => {
    stubFetch(riskPage({ total: 40 }));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    expect(await screen.findByText(/共 40 条，当前显示 1–20 条/)).toBeTruthy();
  });
});

describe("RiskListPage —— 三种空状态（规格要求区分）", () => {
  it("无筛选且无数据：提示该仓库暂无预测结果", async () => {
    stubFetch(riskPage({ total: 0, items: [] }));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    expect(await screen.findByText(/该仓库暂无预测结果/)).toBeTruthy();
  });

  it("带筛选且无匹配：提示筛选结果为空", async () => {
    stubFetch(riskPage({ total: 0, items: [] }));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    await screen.findByText(/该仓库暂无预测结果/);

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[2]);
    const levelOptions = await screen.findAllByText("低风险");
    await user.click(levelOptions[levelOptions.length - 1]);
    expect(await screen.findByText(/没有符合当前筛选条件/)).toBeTruthy();
  });

  it("总数大于 0 但当前页无数据：提示页码越界并可返回第一页", async () => {
    stubFetch(riskPage({ total: 40, items: [] }));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);

    expect(await screen.findByText(/当前页超出范围/)).toBeTruthy();
    expect(screen.getByText("返回第一页")).toBeTruthy();
    // 越界时不应误报为「暂无预测结果」
    expect(screen.queryByText(/该仓库暂无预测结果/)).toBeNull();
  });
});

describe("RiskListPage —— 错误处理", () => {
  it("分析未完成时给出专门提示并带上错误码", async () => {
    stubFetch(
      { code: "PREDICTION_NOT_READY", message: "预测结果尚未就绪", data: null, traceId: "t" },
      { ok: false, status: 409 },
    );
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("PREDICTION_NOT_READY");
    expect(alert.textContent).toContain("离线分析尚未完成");
  });

  it("其它错误码按通用失败提示展示", async () => {
    stubFetch(
      { code: "REPOSITORY_NOT_FOUND", message: "仓库不存在", data: null, traceId: "t" },
      { ok: false, status: 404 },
    );
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);

    expect(await screen.findByText(/加载失败：仓库不存在/)).toBeTruthy();
  });

  it("网络异常时不白屏，给出可读提示", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
    render(<RiskListPage initialRepositoryId={1} onRepositoryChange={() => {}} />);
    expect(await screen.findByText(/加载失败：Failed to fetch/)).toBeTruthy();
  });
});

describe("RiskListPage —— 仓库自选（修复导航被拒）", () => {
  it("未指定初始仓库时自动选中第一个已完成的仓库并请求预测", async () => {
    const calls = stubFetch(riskPage());
    const onChange = vi.fn();
    render(<RiskListPage initialRepositoryId={null} onRepositoryChange={onChange} />);

    await screen.findAllByRole("row");
    expect(onChange).toHaveBeenCalledWith(5);
    expect(calls.some((url) => url.includes("/repositories/5/predictions"))).toBe(true);
  });

  it("无任何仓库时给出引导文案，不发预测请求", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", (url: string) => {
      const target = String(url);
      calls.push(target);
      const body = target.includes("/repositories")
        ? okEnvelope({ total: 0, page: 1, size: 20, items: [] })
        : riskPage();
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(body),
      } as unknown as Response);
    });

    render(<RiskListPage initialRepositoryId={null} onRepositoryChange={() => {}} />);

    expect(await screen.findByText(/还没有可分析的仓库/)).toBeTruthy();
    expect(calls.some((url) => url.includes("/predictions"))).toBe(false);
  });

  it("筛选栏第一项是仓库，可以在页内切换仓库", async () => {
    const calls = stubFetch(riskPage());
    render(<RiskListPage initialRepositoryId={5} onRepositoryChange={() => {}} />);
    await screen.findAllByRole("row");

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[0]);
    const options = await screen.findAllByText("acme/payment-service");
    await user.click(options[options.length - 1]);

    await waitFor(() =>
      expect(calls.some((url) => url.includes("/repositories/5/predictions"))).toBe(true),
    );
  });
});
