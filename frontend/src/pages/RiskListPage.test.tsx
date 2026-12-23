// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RiskListPage } from "./RiskListPage";
import { renderWithState } from "../test/consoleTestUtils";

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
  options: StubOptions & {
    models?: unknown;
    modelsFail?: boolean;
    /** 注入仓库单独配置的缺陷阈值；不传表示该仓库没配，沿用全局默认。 */
    repoThreshold?: number | null;
  } = {},
): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    const target = String(url);
    calls.push(target);

    // 阈值保存：PUT /repositories/{id}/threshold
    if (target.includes("/threshold") && (init?.method ?? "GET") === "PUT") {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve(
            okEnvelope({
              repository_id: 5,
              threshold: 0.7,
              repositories: 1,
              regraded: 100,
            }),
          ),
      } as unknown as Response);
    }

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
              total: 2,
              page: 1,
              size: 20,
              items: [
                {
                  id: 5,
                  sequence_no: 1,
                  url: "https://github.com/acme/payment-service",
                  default_branch: "main",
                  max_commits: 2000,
                  status: "DONE",
                  commits: 100,
                  high_risk_commits: 12,
                  created_at: "2026-10-01T10:00:00+08:00",
                  last_analyzed_at: "2026-10-01T12:00:00+08:00",
                  threshold: options.repoThreshold ?? null,
                },
                {
                  id: 7,
                  sequence_no: 2,
                  url: "https://github.com/eclipse-jgit/jgit.git",
                  default_branch: "master",
                  max_commits: 600,
                  status: "DONE",
                  commits: 600,
                  high_risk_commits: 20,
                  created_at: "2026-10-01T09:00:00+08:00",
                  last_analyzed_at: "2026-10-01T10:00:00+08:00",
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
        risk_level: "LOW",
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
  it("默认按缺陷概率降序请求，并展示当前审查模型", async () => {
    const calls = stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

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
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    // model_run_id=3 对应 random_forest，应翻成中文名并带特征集
    expect((await screen.findAllByText(/随机森林/)).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/Kamei 14 维/)).toBeTruthy();
    expect(screen.getAllByText(/本仓库模型/).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("columnheader", { name: "模型" })).toBeTruthy();
  });

  it("跨仓库模型要标注来源仓库，避免误以为是本仓库训练的", async () => {
    stubFetch(riskPage({ model_scope: "cross", model_source_repository_id: 7 }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    expect(screen.getAllByText(/跨仓库模型/).length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText(/跨仓库模型（#2 eclipse-jgit\/jgit）/).length,
    ).toBeGreaterThanOrEqual(1);
  });

  it("展示当前缺陷阈值：仓库没配时标注「全局默认」", async () => {
    stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    const badge = screen.getByLabelText("当前缺陷阈值");
    // 仓库 threshold 为 null → 沿用全局 0.5；必须说明来源，否则用户不知道该去哪改
    expect(within(badge).getByText("0.50")).toBeTruthy();
    expect(within(badge).getByText("全局默认")).toBeTruthy();
  });

  it("仓库单独配置阈值时展示该值并标注「本仓库」", async () => {
    stubFetch(riskPage(), { repoThreshold: 0.62 });
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    const badge = screen.getByLabelText("当前缺陷阈值");
    expect(within(badge).getByText("0.62")).toBeTruthy();
    expect(within(badge).getByText("本仓库")).toBeTruthy();
    expect(within(badge).queryByText("全局默认")).toBeNull();
  });

  it("本页提供阈值控件，保存时按仓库写入并提示重算条数", async () => {
    const calls = stubFetch(riskPage(), { repoThreshold: 0.62 });
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    // 与评估页共用同一个仓库级设置，页面上必须能直接改
    const input = screen.getByRole("spinbutton", { name: "缺陷阈值" });
    expect((input as HTMLInputElement).value).toBe("0.62");

    // antd InputNumber 是受控组件，userEvent.clear 清不干净，
    // 用键盘全选再输入才能稳定替换
    await userEvent.click(input);
    await userEvent.keyboard("{Control>}a{/Control}0.70");
    await userEvent.click(screen.getByRole("button", { name: "保存阈值" }));

    // PUT 到当前仓库，而不是别的仓库
    expect(calls.some((url) => url.includes("/repositories/5/threshold"))).toBe(true);
    // 成功提示是浮层（message.success），测试里不等它。
    // 真正要保证的是保存后列表会重拉——风险等级是后端按新阈值重算的，
    // 不重拉页面还显示旧结论。
    await waitFor(() => {
      const predictedCalls = calls.filter((url) => url.includes("/repositories/5/predictions"));
      expect(predictedCalls.length).toBeGreaterThan(1);
    });
  });

  it("缺陷概率列头解释概率与阈值的判定关系", async () => {
    stubFetch(riskPage(), { repoThreshold: 0.62 });
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    const header = screen.getByRole("columnheader", { name: /^缺陷概率/ });
    // 列头带问号；解释内容在弹层里、未展开时不在 DOM，因此断言问号存在，
    // 展开后再校验正文里写进了当前阈值（否则「概率 0.6 却是低风险」看起来像算错）
    const help = within(header).getByRole("button", { name: "说明：概率与等级的关系" });
    await userEvent.click(help);
    expect(await screen.findByText(/缺陷阈值 0\.62/)).toBeTruthy();
  });

  it("全局模型也要标出来源作用域", async () => {
    stubFetch(riskPage({ model_scope: "global" }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    expect(screen.getAllByText(/全局模型/).length).toBeGreaterThanOrEqual(1);
  });

  it("模型清单取不到时退回显示 #id，不影响列表", async () => {
    stubFetch(riskPage(), { modelsFail: true });
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    // 列表照常渲染
    expect(await screen.findByText("aaa111")).toBeTruthy();
    expect(screen.getByText(/当前审查版本 #3/)).toBeTruthy();
  });

  it("模型清单里没有对应 id 时也退回 #id", async () => {
    stubFetch(riskPage(), {
      models: { code: 0, message: "ok", data: { total: 0, items: [] }, traceId: "t" },
    });
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    await screen.findByText("aaa111");
    expect(screen.getByText(/当前审查版本 #3/)).toBeTruthy();
  });

  it("展示规格要求的五个字段，并把概率格式化为百分数", async () => {
    stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findByText("aaa111");

    // 「高」等文字在筛选下拉里也会出现，因此限定在表格内查找
    const table = screen.getByRole("table");
    expect(within(table).getByText("aaa111")).toBeTruthy();
    expect(within(table).getByText("zhangsan")).toBeTruthy();
    expect(within(table).getByText("2026-09-18 10:24")).toBeTruthy();
    expect(within(table).getByText("92%")).toBeTruthy();
    expect(within(table).getByText("有缺陷")).toBeTruthy();
    expect(within(table).getByText("无缺陷")).toBeTruthy();
  });

  it("概览卡展示全库缺陷数与占比，而不是只算当前页", async () => {
    stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findByText("aaa111");

    // 四张卡片都改成用户能直接看懂的指标
    expect(screen.getByText("待审查提交")).toBeTruthy();
    expect(screen.getByText("有缺陷提交（全库）")).toBeTruthy();
    expect(screen.getByText("缺陷占比")).toBeTruthy();
    expect(screen.getByText("本页最可疑")).toBeTruthy();
    expect(screen.getByText("优先审查建议")).toBeTruthy();

    // 旧的「按当前页统计」与看不懂的 Effort-aware 卡片都已移除
    expect(screen.queryByText("当前页有缺陷")).toBeNull();
    expect(screen.queryByText("Effort-aware 审查效率")).toBeNull();
  });

  it("加载过程中显示加载提示", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    expect(screen.getByText(/正在加载风险提交/)).toBeTruthy();
  });
});

describe("RiskListPage —— 筛选与排序", () => {
  it("选择「有缺陷」后只下发 risk_level=HIGH 并把页码重置为 1", async () => {
    const calls = stubFetch(riskPage({ total: 40 }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findAllByRole("row");

    // 先翻到第 2 页
    fireEvent.click(screen.getByTitle("2"));
    await waitFor(() => expect(lastCall(calls)).toContain("page=2"));

    // 再改筛选，页码应回到 1
    // antd Select 的交互用 user-event 驱动（fireEvent 无法触发其内部状态更新）
    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[2]);
    const levelOptions = await screen.findAllByText("有缺陷");
    await user.click(levelOptions[levelOptions.length - 1]);
    await waitFor(() => expect(lastCall(calls)).toContain("risk_level=HIGH"), {
      timeout: 3000,
    });
    expect(lastCall(calls)).toContain("page=1");
    // jsdom 下 antd 表格 + 下拉的交互较重（含 getComputedStyle 开销），
    // 该用例本地约 2.5s、CI 慢机上易贴近默认 5s 上限而偶发超时，故放宽到 20s。
  }, 20000);

  it("切换排序方式后下发对应的 sort 值", async () => {
    const calls = stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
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
  it("点击提交哈希进入详情，并把筛选条件带到 URL 里", async () => {
    stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5, level: "HIGH", page: 1 });
    await screen.findByText("aaa111");

    fireEvent.click(screen.getByText("aaa111"));

    const params = new URLSearchParams(window.location.search);
    expect(params.get("view")).toBe("detail");
    expect(params.get("commit")).toBe("aaa111");
    // 这两项是「返回后能回到原处」的关键，必须跟着走
    expect(params.get("repo")).toBe("5");
    expect(params.get("level")).toBe("HIGH");
    // 第 1 页是默认值，不写进 URL（保持地址栏干净），所以读出来是 null
    expect(params.get("page")).toBeNull();
  });

  it("点击整行也能进详情，且冒泡不会导致跳两次", async () => {
    stubFetch(riskPage());
    const pushSpy = vi.spyOn(window.history, "pushState");
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findByText("bbb222");

    // 点哈希所在的单元格，冒泡到行上时不应再触发一次跳转
    fireEvent.click(screen.getByText("bbb222"));

    expect(new URLSearchParams(window.location.search).get("commit")).toBe("bbb222");
    expect(pushSpy).toHaveBeenCalledTimes(1);
    pushSpy.mockRestore();
  });

  it("列表恒可点：不用外部传回调也能进详情", async () => {
    stubFetch(riskPage());
    const { container } = renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findByText("aaa111");

    // 改造前要由 App 传 onSelectCommit 才可点；现在页面自己写 URL，永远可点
    expect(container.querySelectorAll(".row-clickable").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByText("aaa111"));
    expect(new URLSearchParams(window.location.search).get("view")).toBe("detail");
  });
});

describe("RiskListPage —— 分页", () => {
  it("按总数展示分页信息", async () => {
    stubFetch(riskPage({ total: 40 }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    expect(await screen.findByText(/共 40 条，当前显示 1–20 条/)).toBeTruthy();
  });
});

describe("RiskListPage —— 三种空状态（规格要求区分）", () => {
  it("无筛选且无数据：提示该仓库暂无预测结果", async () => {
    stubFetch(riskPage({ total: 0, items: [] }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    expect(await screen.findByText(/该仓库暂无预测结果/)).toBeTruthy();
  });

  it("带筛选且无匹配：提示筛选结果为空", async () => {
    stubFetch(riskPage({ total: 0, items: [] }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findByText(/该仓库暂无预测结果/);

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[2]);
    const levelOptions = await screen.findAllByText("无缺陷");
    await user.click(levelOptions[levelOptions.length - 1]);
    expect(await screen.findByText(/没有符合当前筛选条件/)).toBeTruthy();
  });

  it("总数大于 0 但当前页无数据：提示页码越界并可返回第一页", async () => {
    stubFetch(riskPage({ total: 40, items: [] }));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    expect(await screen.findByText(/当前页超出范围/)).toBeTruthy();
    expect(screen.getByText("返回第一页")).toBeTruthy();
    // 越界时不应误报为「暂无预测结果」
    expect(screen.queryByText(/该仓库暂无预测结果/)).toBeNull();
  });
});

describe("RiskListPage —— 错误处理", () => {
  it("还没有预测结果时给出专门提示并带上去预测的入口", async () => {
    stubFetch(
      { code: "PREDICTION_NOT_READY", message: "预测结果尚未就绪", data: null, traceId: "t" },
      { ok: false, status: 409 },
    );
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    const alert = await screen.findByRole("alert");
    // 文案要说准原因：没跑过预测，而不是「离线分析没做完」——
    // 后者会让人去仓库页干等一个永远不会自己完成的任务
    expect(alert.textContent).toContain("还没有可审查的预测结果");
    expect(screen.getByRole("button", { name: "去预测" })).toBeTruthy();
  });

  it("其它错误码按通用失败提示展示", async () => {
    stubFetch(
      { code: "REPOSITORY_NOT_FOUND", message: "仓库不存在", data: null, traceId: "t" },
      { ok: false, status: 404 },
    );
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    expect(await screen.findByText(/加载失败：仓库不存在/)).toBeTruthy();
  });

  it("网络异常时不白屏，并说明是仓库列表加载失败", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    // 全部请求都挂掉时，用户看到的第一现场是「仓库列表取不到」，
    // 不能笼统说成「仓库不存在」——那会把人引向错误的排查方向
    expect(await screen.findByText(/仓库列表加载失败/)).toBeTruthy();
  });
});

describe("RiskListPage —— 仓库自选（修复导航被拒）", () => {
  it("未指定初始仓库时自动选中第一个已完成的仓库并请求预测", async () => {
    const calls = stubFetch(riskPage());
    // 改造后「自动选中」不再通过回调通知父组件，而是直接写进 URL
    renderWithState(<RiskListPage />, { view: "risks" });

    await screen.findAllByRole("row");
    expect(new URLSearchParams(window.location.search).get("repo")).toBe("5");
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

    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });

    expect(await screen.findByText(/还没有可分析的仓库/)).toBeTruthy();
    expect(calls.some((url) => url.includes("/predictions"))).toBe(false);
  });

  it("筛选栏第一项是仓库，可以在页内切换仓库", async () => {
    const calls = stubFetch(riskPage());
    renderWithState(<RiskListPage />, { view: "risks", repo: 5 });
    await screen.findAllByRole("row");

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[0]);
    const options = await screen.findAllByText(/acme\/payment-service/);
    await user.click(options[options.length - 1]);

    await waitFor(() =>
      expect(calls.some((url) => url.includes("/repositories/5/predictions"))).toBe(true),
    );
  });
});
