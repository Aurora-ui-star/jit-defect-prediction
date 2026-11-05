// @vitest-environment jsdom
import { App as AntApp } from "antd";
import { cleanup, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RiskListPage } from "./RiskListPage";
import { sanitizeFilename, saveBlob } from "../utils/download";
import { renderWithState } from "../test/consoleTestUtils";

/** message 由 antd 的 App 上下文提供，缺了它提示不会渲染出来。 */
function renderPage() {
  return renderWithState(
    <AntApp>
      <RiskListPage />
    </AntApp>,
    { view: "risks", repo: 5 },
  );
}

afterEach(cleanup);

const REPO = {
  id: 5,
  url: "https://github.com/github/gitignore",
  default_branch: "main",
  max_commits: 2000,
  status: "DONE",
  commits: 120,
  high_risk_commits: 3,
  created_at: "2026-10-01T00:00:00",
  last_analyzed_at: "2026-10-20T09:50:00",
};

const ITEM = {
  commit_hash: "5b50e4c8576547cd75f542a9e39f316032b5e940",
  author: "Guilherme Ramos",
  committed_at: "2019-05-01T18:06:26",
  risk_probability: 0.675,
  risk_level: "MEDIUM",
  top_factors: [],
};

/** 记录每次 fetch 的 URL，并返回预设响应。 */
function stubFetch(exportResponse: () => Response) {
  const urls: string[] = [];
  vi.stubGlobal("fetch", (input: string) => {
    const url = String(input);
    urls.push(url);
    if (url.includes("/predictions/export")) {
      return Promise.resolve(exportResponse());
    }
    const body = url.includes("/predictions")
      ? { code: 0, message: "ok", data: { total: 1, page: 1, size: 20, model_run_id: 1, items: [ITEM] }, traceId: "t" }
      : { code: 0, message: "ok", data: { total: 1, page: 1, size: 20, items: [REPO] }, traceId: "t" };
    return Promise.resolve({
      ok: true,
      status: 200,
      headers: new Headers({ "content-type": "application/json" }),
      json: () => Promise.resolve(body),
    } as Response);
  });
  return urls;
}

function csvResponse(rowCount: number) {
  return {
    ok: true,
    status: 200,
    headers: new Headers({
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": 'attachment; filename="risk_commits_gitignore.csv"',
      "x-risk-count": String(rowCount),
    }),
    blob: () => Promise.resolve(new Blob(["commit_hash\nabc\n"], { type: "text/csv" })),
    json: () => Promise.reject(new Error("not json")),
  } as unknown as Response;
}

function jsonErrorResponse(code: string, message: string) {
  return {
    ok: false,
    status: 409,
    headers: new Headers({ "content-type": "application/json" }),
    json: () => Promise.resolve({ code, message, data: null, traceId: "t" }),
  } as unknown as Response;
}

describe("sanitizeFilename", () => {
  it("替换文件名里的非法字符", () => {
    expect(sanitizeFilename("a/b:c?.csv")).toBe("a_b_c_.csv");
  });

  it("空名回落到默认值", () => {
    expect(sanitizeFilename("   ")).toBe("download.csv");
  });
});

describe("saveBlob", () => {
  beforeEach(() => {
    // jsdom 没有这些 API，补最小实现以验证调用顺序
    vi.stubGlobal("URL", {
      createObjectURL: vi.fn(() => "blob:mock"),
      revokeObjectURL: vi.fn(),
    });
  });

  it("创建链接、点击、移除并回收 URL", () => {
    const click = vi.fn();
    const realCreate = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag: string) => {
      const el = realCreate(tag);
      if (tag === "a") el.click = click;
      return el;
    });

    saveBlob(new Blob(["x"]), "a.csv");

    expect(click).toHaveBeenCalledTimes(1);
    expect(URL.createObjectURL).toHaveBeenCalled();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:mock");
    expect(document.querySelector("a[download]")).toBeNull();
  });
});

describe("RiskListPage —— 导出 CSV", () => {
  it("点击导出请求的是导出接口，并带上当前筛选条件", async () => {
    const urls = stubFetch(() => csvResponse(1));
    vi.stubGlobal("URL", { createObjectURL: () => "blob:m", revokeObjectURL: () => {} });

    renderPage();
    await screen.findByText("Guilherme Ramos");

    await userEvent.click(screen.getByRole("button", { name: /导出 CSV/ }));

    await waitFor(() => {
      const exportUrl = urls.find((url) => url.includes("/predictions/export"));
      expect(exportUrl).toBeDefined();
    });
    const exportUrl = urls.find((url) => url.includes("/predictions/export"))!;
    // 输入契约：带仓库 id、不带分页参数
    expect(exportUrl).toContain("/repositories/5/predictions/export");
    expect(exportUrl).not.toContain("page=");
  });

  it("未就绪时给出可操作的提示，而不是笼统的导出失败", async () => {
    stubFetch(() => jsonErrorResponse("PREDICTION_NOT_READY", "预测结果尚未生成"));

    renderPage();
    await screen.findByText("Guilherme Ramos");

    await userEvent.click(screen.getByRole("button", { name: /导出 CSV/ }));

    expect(await screen.findByText(/尚无预测结果，暂无可导出的风险清单/)).toBeTruthy();
  });

  it("筛选结果为空时导出按钮不可用", async () => {
    // total 为 0 时不应让用户导出一个只有表头的空文件
    vi.stubGlobal("fetch", (input: string) => {
      const url = String(input);
      const body = url.includes("/predictions")
        ? { code: 0, message: "ok", data: { total: 0, page: 1, size: 20, model_run_id: 1, items: [] }, traceId: "t" }
        : { code: 0, message: "ok", data: { total: 1, page: 1, size: 20, items: [REPO] }, traceId: "t" };
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: () => Promise.resolve(body),
      } as Response);
    });

    renderPage();
    // 不依赖空态文案（total=0 且未筛选时走的是「暂无预测」分支），直接看按钮状态
    const button = (await screen.findByRole("button", {
      name: /导出 CSV/,
    })) as HTMLButtonElement;
    await waitFor(() => expect(button.disabled).toBe(true));
  });
});
