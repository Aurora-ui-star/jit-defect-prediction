// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithState } from "../test/consoleTestUtils";

import { EvaluationPage } from "./EvaluationPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const REPOSITORY = {
  id: 7,
  url: "https://github.com/eclipse-jgit/jgit.git",
  default_branch: "master",
  max_commits: 600,
  status: "DONE",
  commits: 600,
  high_risk_commits: 223,
  created_at: "2026-10-29T08:19:16+00:00",
  last_analyzed_at: "2026-10-29T08:19:54+00:00",
  stage: null,
  progress_done: 600,
  progress_total: 600,
  progress_percent: 100,
  progress_updated_at: null,
  defect_threshold: 0.5,
  threshold: 0.5,
};

const REPOSITORIES = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: { total: 1, page: 1, size: 100, items: [REPOSITORY] },
};

const REPO_MODEL = {
  id: 11,
  name: "logistic-7-11",
  model_type: "logistic",
  feature_set: "kamei14",
  trained_at: "2026-11-01T08:00:00",
  auc: 0.88,
  f1: 0.61,
  precision: 0.57,
  recall: 0.66,
  mcc: 0.5,
  recall_at_20pct_loc: 0.44,
  popt: 0.33,
  threshold: 0.5,
  is_active: true,
  repository_id: 7,
};

const GLOBAL_MODEL = {
  ...REPO_MODEL,
  id: 3,
  name: "logistic-global-3",
  auc: 0.79,
  f1: 0.52,
  precision: 0.5,
  recall: 0.55,
  mcc: 0.4,
  threshold: 0.5,
  is_active: true,
  repository_id: null,
};

const DEEP_MODEL = {
  ...REPO_MODEL,
  id: 12,
  name: "dnn-7-12",
  model_type: "dnn",
  feature_set: "kamei14+semantic",
  auc: 0.83,
};

const OLDER_REPO_MODEL = {
  ...REPO_MODEL,
  id: 10,
  name: "logistic-7-10",
  trained_at: "2026-10-31T08:00:00",
  auc: 0.81,
};

function stubApi(models = [REPO_MODEL, GLOBAL_MODEL]) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    calls.push(path);
    let payload: unknown = { code: 0, message: "ok", traceId: "t", data: null };
    if (path.includes("/threshold")) {
      payload = {
        code: 0,
        message: "ok",
        traceId: "t",
        data: { repository_id: 7, threshold: 0.7, regraded: 12 },
      };
    } else if (path.includes("/models")) {
      payload = {
        code: 0,
        message: "ok",
        traceId: "t",
        data: { total: models.length, items: models },
      };
    } else if (path.includes("/repositories/7")) {
      payload = { code: 0, message: "ok", traceId: "t", data: REPOSITORY };
    } else if (path.includes("/repositories?")) {
      payload = REPOSITORIES;
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      headers: { get: () => null },
      json: () => Promise.resolve(payload),
      text: () => Promise.resolve(""),
    } as unknown as Response);
  });
  return { calls };
}

describe("评估页 —— 指标勾选与模型来源", () => {
  it("同时列出本仓库模型与全局模型，并标明来源", async () => {
    stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    expect(await screen.findByText("logistic-7-11")).toBeTruthy();
    expect(screen.getByText("logistic-global-3")).toBeTruthy();
    expect(screen.getByText("本仓库模型")).toBeTruthy();
    expect(screen.getByText("全局模型")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "特征集" })).toBeTruthy();
    expect(screen.getAllByText("仅专家特征").length).toBeGreaterThan(0);
    expect(screen.getByText(/同一个算法出现两行是正常的/)).toBeTruthy();
  });

  it("按勾选的指标请求并只渲染对应列", async () => {
    const { calls } = stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("logistic-7-11");
    expect(
      calls.some((path) => path.includes("metrics=auc,f1,precision,mcc")),
    ).toBe(true);

    fireEvent.click(screen.getByRole("checkbox", { name: "Precision" }));

    await waitFor(() => {
      const lastModels = [...calls].reverse().find((path) => path.includes("/models"));
      expect(lastModels).toBeTruthy();
      expect(lastModels).not.toContain("precision");
    });
    expect(screen.queryByRole("columnheader", { name: "Precision" })).toBeNull();
    // Recall 由后端按阈值实时重算，始终作为固定列展示
    expect(screen.getByRole("columnheader", { name: "Recall（阈值）" })).toBeTruthy();
  });

  it("展示评估阈值列，每个模型都带自己的判定阈值", async () => {
    stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("logistic-7-11");
    expect(screen.getByRole("columnheader", { name: "评估阈值" })).toBeTruthy();
    // 两个模型行各有一个 0.50
    expect(screen.getAllByText("0.50").length).toBeGreaterThanOrEqual(2);
  });

  it("默认每个算法与特征集只展示最新一条，可切换查看历史", async () => {
    stubApi([REPO_MODEL, OLDER_REPO_MODEL, GLOBAL_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    expect(await screen.findByText("logistic-7-11")).toBeTruthy();
    expect(screen.queryByText("logistic-7-10")).toBeNull();
    expect(screen.getByText(/已隐藏 1 条历史记录/)).toBeTruthy();

    fireEvent.click(screen.getByRole("switch", { name: "显示历史全部模型" }));

    expect(await screen.findByText("logistic-7-10")).toBeTruthy();
  });

  it("支持按算法类别和特征集筛选模型", async () => {
    stubApi([REPO_MODEL, DEEP_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    expect(await screen.findByText("logistic-7-11")).toBeTruthy();
    expect(screen.getByText("dnn-7-12")).toBeTruthy();

    fireEvent.click(screen.getByText("深度学习"));
    await waitFor(() => expect(screen.queryByText("logistic-7-11")).toBeNull());
    expect(screen.getByText("dnn-7-12")).toBeTruthy();

    fireEvent.click(screen.getByText("仅专家"));
    await waitFor(() => expect(screen.queryByText("dnn-7-12")).toBeNull());
  });

  it("保存阈值后提示重算预测与模型指标，并重新拉取指标", async () => {
    const { calls } = stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("logistic-7-11");
    const before = calls.filter((path) => path.includes("/models")).length;

    const input = screen.getByRole("spinbutton", { name: "缺陷阈值" });
    await userEvent.clear(input);
    await userEvent.type(input, "0.7");
    fireEvent.click(screen.getByRole("button", { name: "保存阈值" }));

    await waitFor(() => {
      expect(
        screen.getByText(/已保存阈值 0\.70，重算 12 条既有预测的结论，模型指标已按新阈值更新/),
      ).toBeTruthy();
    });
    await waitFor(() => {
      expect(calls.filter((path) => path.includes("/models")).length).toBeGreaterThan(before);
    });
  });

  it("提供缺陷阈值滑块", async () => {
    stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("logistic-7-11");
    expect(screen.getByRole("slider", { name: "缺陷阈值滑块" })).toBeTruthy();
  });
});
