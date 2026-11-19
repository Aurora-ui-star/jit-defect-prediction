// @vitest-environment jsdom
import { cleanup, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithState } from "../test/consoleTestUtils";

import { PredictPage } from "./PredictPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const REPOSITORY = {
  id: 2,
  url: "https://github.com/psf/requests.git",
  default_branch: "main",
  max_commits: 3000,
  status: "DONE",
  commits: 2670,
  high_risk_commits: 121,
  created_at: "2026-11-12T23:00:00+00:00",
  last_analyzed_at: "2026-11-13T00:32:00+00:00",
  stage: null,
  progress_done: 2670,
  progress_total: 2670,
  progress_percent: 100,
  progress_updated_at: null,
  defect_threshold: 0.5,
  threshold: 0.5,
};

const MODEL = {
  id: 8,
  name: "xgboost-2-8",
  model_type: "xgboost",
  feature_set: "kamei14+semantic",
  trained_at: "2026-11-13T00:30:00",
  auc: 0.791,
  f1: 0.2,
  precision: 0.3,
  recall: 0.4,
  mcc: 0.15,
  recall_at_20pct_loc: 0.2,
  popt: 0.5,
  threshold: 0.5,
  is_active: true,
  repository_id: 2,
};

function stubApi(items: unknown[] = [MODEL]) {
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    let data: unknown = null;
    if (path.includes("/repositories?")) {
      data = { total: 1, page: 1, size: 100, items: [REPOSITORY] };
    } else if (path.includes("/models")) {
      data = { total: items.length, items };
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      headers: { get: () => "application/json" },
      json: () => Promise.resolve({ code: 0, message: "ok", traceId: "t", data }),
    });
  });
}

it("URL 里带旧模型时不会自动勾选“显示历史”", async () => {
  const older = { ...MODEL, id: 9, name: "xgboost-2-9", is_active: false, trained_at: "2026-11-12T00:30:00" };
  stubApi([older, MODEL]);

  renderWithState(<PredictPage />, { view: "predict", repo: 2, model: 9 });

  const checkbox = await screen.findByRole("checkbox", {
    name: /显示其他仓库与历史版本/,
  });
  expect((checkbox as HTMLInputElement).checked).toBe(false);
  // 旧模型仍然作为一个可识别选项存在，下拉框不会显示成裸 id
  expect(await screen.findByText(/xgboost-2-9|XGBoost/)).toBeTruthy();
});

describe("预测页 —— 结果去向说明", () => {
  it("提示发起预测后风险列表会展示该模型的结果", async () => {
    stubApi();
    renderWithState(<PredictPage />, { repo: 2 });

    await waitFor(() => {
      expect(screen.getByText(/XGBoost · 8/)).toBeTruthy();
    });
    expect(
      screen.getByText(/该仓库的风险列表会改为展示这个模型的结果/),
    ).toBeTruthy();
  });
});
