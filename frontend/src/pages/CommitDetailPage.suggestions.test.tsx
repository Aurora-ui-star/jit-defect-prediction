// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CommitDetailPage } from "./CommitDetailPage";
import { renderWithState } from "../test/consoleTestUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const BASE_DETAIL = {
  commit_hash: "a1b2c3d",
  risk_probability: 0.92,
  risk_level: "HIGH" as const,
  features: { f3_nf: 3 },
  top_factors: [
    {
      feature: "NF 修改文件数",
      value: 3,
      contribution: 0.82,
      description: "修改文件数偏多，缺陷引入可能性上升",
    },
  ],
};

interface LocalizationStub {
  commit_hash: string;
  available: boolean;
  note: string;
  reason: string | null;
  lines: { file: string; line: number; score: number; level: "HIGH" | "MEDIUM" | "LOW" }[];
}

const LOCALIZATION: LocalizationStub = {
  commit_hash: "a1b2c3d",
  available: true,
  note: "可疑度由风险归因分摊得到，仅作评审优先级提示，不代表该行存在缺陷。",
  reason: null,
  lines: [
    { file: "core/a.py", line: 12, score: 0.87, level: "HIGH" },
    { file: "core/a.py", line: 13, score: 0.52, level: "MEDIUM" },
  ],
};

function stubFetch(detail: Record<string, unknown>, localization: LocalizationStub = LOCALIZATION) {
  const fetchMock = vi.fn((url: string) => {
    const payload = String(url).includes("/localization")
      ? { code: 0, message: "ok", traceId: "t", data: localization }
      : { code: 0, message: "ok", traceId: "t", data: { ...BASE_DETAIL, ...detail } };
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(payload),
    } as unknown as Response);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("CommitDetailPage 修复建议与行级定位", () => {
  it("展示修复建议、依据的风险因素与免责说明", async () => {
    stubFetch({
      fix_suggestions: [
        { suggestion: "缩小单次提交的文件范围，把无关修改拆到独立提交", risk_factors: ["NF 修改文件数"] },
      ],
      fix_suggestion_note: null,
      fix_suggestion_disclaimer: "以下为方向性提示，不代表可直接应用的代码补丁。",
    });

    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });

    await waitFor(() =>
      expect(screen.getByText(/缩小单次提交的文件范围/)).toBeTruthy(),
    );
    // 风险因素名会同时出现在归因列表与建议标签里，这里只断言至少有一处
    expect(screen.getAllByText("NF 修改文件数").length).toBeGreaterThan(0);
    expect(screen.getByText(/不代表可直接应用的代码补丁/)).toBeTruthy();
  });

  it("没有建议时展示无法生成的原因", async () => {
    stubFetch({
      fix_suggestions: [],
      fix_suggestion_note: "该提交未被判为高风险，不生成修复建议",
    });

    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });

    await waitFor(() =>
      expect(screen.getByText(/未被判为高风险/)).toBeTruthy(),
    );
  });

  it("点击按钮后按需加载可疑代码行并展示等级", async () => {
    stubFetch({});

    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    await waitFor(() => expect(screen.getByText("NF 修改文件数")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "查看可疑代码行" }));

    await waitFor(() => expect(screen.getAllByText("core/a.py").length).toBe(2));
    expect(screen.getByText("12")).toBeTruthy();
    expect(screen.getByText("0.87")).toBeTruthy();
    // 页面顶部的缺陷结论之外，行级定位用的是可疑度标签（高可疑），两者不混用
    expect(screen.getAllByText("有缺陷").length).toBeGreaterThan(0);
    expect(screen.getAllByText("高可疑").length).toBeGreaterThan(0);
  });

  it("缺少归因数据时不给行级评分，只展示原因", async () => {
    stubFetch({}, {
      commit_hash: "a1b2c3d",
      available: false,
      note: "可疑度由风险归因分摊得到，仅作评审优先级提示，不代表该行存在缺陷。",
      reason: "该提交没有可用的风险归因数据，无法给出行级定位",
      lines: [],
    });

    renderWithState(<CommitDetailPage />, { view: "detail", commit: "a1b2c3d" });
    await waitFor(() => expect(screen.getByText("NF 修改文件数")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "查看可疑代码行" }));

    await waitFor(() =>
      expect(screen.getByText(/没有可用的风险归因数据/)).toBeTruthy(),
    );
    expect(screen.queryByText("core/a.py")).toBeNull();
  });
});
