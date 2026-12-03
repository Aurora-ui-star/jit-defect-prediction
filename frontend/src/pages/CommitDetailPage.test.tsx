// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CommitDetailPage } from "./CommitDetailPage";
import { FEATURE_META } from "../utils/features";
import { renderWithState } from "../test/consoleTestUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

interface StubOptions {
  ok?: boolean;
  status?: number;
}

function stubFetch(payload: unknown, options: StubOptions = {}): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    calls.push(String(url));
    const response = {
      ok: options.ok ?? true,
      status: options.status ?? 200,
      json: () => Promise.resolve(payload),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return calls;
}

/** 造一个正常的 API-04 响应，特征按设计文档示例只给 3 项。 */
function detailEnvelope(overrides: Record<string, unknown> = {}): unknown {
  return {
    code: 0,
    message: "ok",
    traceId: "t",
    data: {
      commit_hash: "a1b2c3d",
      risk_probability: 0.92,
      risk_level: "HIGH",
      features: { f3_nf: 3, f6_ld: 46, f4_entropy: 0.77 },
      top_factors: [
        {
          feature: "NF 修改文件数",
          value: 3,
          contribution: 0.82,
          description: "修改文件数偏多，缺陷引入可能性上升",
        },
      ],
      ...overrides,
    },
  };
}

describe("CommitDetailPage —— 正常展示", () => {
  it("请求 API-04 并展示提交哈希、概率与结论", async () => {
    const calls = stubFetch(detailEnvelope());
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });

    expect(await screen.findByText("a1b2c3d")).toBeTruthy();
    expect(calls[0]).toBe("/api/v1/commits/a1b2c3d?method=shap");
    // 顶部「提交信息」与下方「风险结论」用同一精度（整数），不再一处 92.0% 一处 92%
    expect(screen.getAllByText(/^92%$/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("有缺陷").length).toBeGreaterThan(0);
  });

  it("特征明细始终展示 14 行，后端只返回 3 项时其余补占位符", async () => {
    stubFetch(detailEnvelope());
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    await screen.findByText("a1b2c3d");

    // 页面含多张表格（提交信息 / 14 维），限定到最后一张 14 维表
    const tables = screen.getAllByRole("table");
    const featureTable = tables[tables.length - 1];
    const rows = within(featureTable).getAllByRole("row");
    // 1 行表头 + 14 行特征
    expect(rows).toHaveLength(15);

    // 已返回的三项有真实取值
    expect(screen.getByText("3")).toBeTruthy();
    expect(screen.getByText("46")).toBeTruthy();
    expect(screen.getByText("0.77")).toBeTruthy();
    // 未返回的项显示占位符，且行数不减
    expect(FEATURE_META).toHaveLength(14);
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(11);
  });

  it("展示 14 维的编号与名称，便于对照设计文档", async () => {
    stubFetch(detailEnvelope());
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    await screen.findByText("a1b2c3d");

    expect(screen.getAllByText("NS").length).toBeGreaterThan(0);
    expect(screen.getAllByText("NUC").length).toBeGreaterThan(0);
    expect(screen.getAllByText("修改子系统数").length).toBeGreaterThan(0);
  });

  it("展示风险因素的自然语言说明（任务 8.3 的核心验收点）", async () => {
    stubFetch(detailEnvelope());
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    // SHAP 归因图展示特征短名与贡献值，下方必须给出可直接阅读的风险说明
    expect((await screen.findAllByText("NF")).length).toBeGreaterThan(0);
    expect(screen.getByText("+0.82")).toBeTruthy();
    expect(
      screen.getByText("修改文件数偏多，缺陷引入可能性上升"),
    ).toBeTruthy();
  });

  it("归因数据为空时给出说明而非空白", async () => {
    stubFetch(detailEnvelope({ top_factors: [] }));
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    expect(await screen.findByText(/暂无可用的风险因素归因数据/)).toBeTruthy();
  });

  it("演示模式完整展示风险因素、修复建议、可疑行与理由", async () => {
    const calls = stubFetch(detailEnvelope());
    renderWithState(<CommitDetailPage />, {
      view: "detail",
      commit: "abc1234def",
      demo: true,
    });

    expect(await screen.findByText("abc1234def")).toBeTruthy();
    expect(screen.getAllByText("LA 新增代码行数").length).toBeGreaterThan(0);
    expect(screen.getByText("可疑理由")).toBeTruthy();
    expect(
      screen.getByText(/该行位于高风险提交的核心改动区/),
    ).toBeTruthy();
    expect(screen.getByText(/把 321 行新增代码拆成/)).toBeTruthy();
    expect(calls).toHaveLength(0);
  });

  it("加载过程中提示加载中", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "abc" });
    expect(screen.getByText(/正在加载提交详情/)).toBeTruthy();
  });
});

describe("CommitDetailPage —— 错误处理", () => {
  it("提交不存在时给出带 COMMIT_NOT_FOUND 的专用提示", async () => {
    stubFetch(
      { code: "COMMIT_NOT_FOUND", message: "提交不存在", data: null, traceId: "t" },
      { ok: false, status: 404 },
    );
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "deadbeef" });

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("COMMIT_NOT_FOUND");
    expect(alert.textContent).toContain("未找到该提交");
  });

  it("其它错误按通用失败提示展示", async () => {
    stubFetch(
      { code: "INTERNAL_ERROR", message: "服务异常", data: null, traceId: "t" },
      { ok: false, status: 500 },
    );
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "abc" });
    expect(await screen.findByText(/加载失败：服务异常/)).toBeTruthy();
  });

  it("网络异常时不白屏", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "abc" });
    expect(await screen.findByText(/加载失败：Failed to fetch/)).toBeTruthy();
  });
});

describe("CommitDetailPage —— 导航", () => {
  it("返回列表时只改 view，保留筛选条件", async () => {
    stubFetch(detailEnvelope());
    // 从「筛了高风险、停在第 3 页」的状态进详情，返回后这些条件必须还在
    renderWithState(<CommitDetailPage />, {
      view: "detail",
      commit: "a1b2c3d",
      repo: 7,
      level: "HIGH",
      page: 3,
    });
    await screen.findByText("a1b2c3d");

    fireEvent.click(screen.getByText("返回列表"));

    const params = new URLSearchParams(window.location.search);
    expect(params.get("view")).toBe("risks");
    expect(params.get("repo")).toBe("7");
    expect(params.get("level")).toBe("HIGH");
    expect(params.get("page")).toBe("3");
    // 返回列表后不再停留在详情视图
    expect(params.get("commit")).toBeNull();
  });

  it("提交哈希会做 URL 编码，避免特殊字符破坏路径", async () => {
    const calls = stubFetch(detailEnvelope());
    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a b/c" });
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toBe("/api/v1/commits/a%20b%2Fc?method=shap");
  });
});

describe("CommitDetailPage —— XAI 方法切换（C3）", () => {
  const shapFactor = {
    feature: "NF 修改文件数",
    value: 3,
    contribution: 0.82,
    description: "SHAP：修改文件数偏多",
  };
  const limeFactor = {
    feature: "LD 删除代码行数",
    value: 46,
    contribution: 0.51,
    description: "LIME：删除代码行数偏多",
  };

  it("默认按 SHAP 请求；切到 LIME 后按 method=lime 重新请求并渲染新结果", async () => {
    const calls: string[] = [];
    let round = 0;
    vi.stubGlobal("fetch", (url: string) => {
      calls.push(String(url));
      if (String(url).includes("/localization")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              code: 0,
              message: "ok",
              traceId: "t",
              data: {
                commit_hash: "a1b2c3d",
                available: false,
                note: "",
                reason: "no data",
                lines: [],
              },
            }),
        } as unknown as Response);
      }
      const payload = detailEnvelope({
        top_factors: round++ === 0 ? [shapFactor] : [limeFactor],
      });
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(payload),
      } as unknown as Response);
    });

    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    await screen.findByText("a1b2c3d");
    expect(calls.some((item) => item.includes("?method=shap"))).toBe(true);
    expect(await screen.findByText(shapFactor.description)).toBeTruthy();

    fireEvent.click(screen.getByText("LIME"));

    await waitFor(() =>
      expect(calls).toContain("/api/v1/commits/a1b2c3d?method=lime"),
    );
    expect(await screen.findByText(limeFactor.description)).toBeTruthy();
    // 卡片角标随所选方法变化，不再固定写 SHAP
    expect(screen.getAllByText("LIME").length).toBeGreaterThan(0);
  });
});
