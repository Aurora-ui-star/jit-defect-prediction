// @vitest-environment jsdom
import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithState } from "../test/consoleTestUtils";

import { PredictPage } from "./PredictPage";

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

function envelope(data: unknown): unknown {
  return { code: 0, message: "ok", traceId: "t", data };
}

/** 造一条模型；默认是本仓库、逻辑回归、较老的那批。 */
function model(overrides: Record<string, unknown> = {}) {
  return {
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
    is_active: false,
    repository_id: 7,
    scope: "repo",
    dataset_key: null,
    batch_id: null,
    ...overrides,
  };
}

/**
 * 按路径分派应答。
 *
 * 预测页挂载时会并发拉仓库、模型、数据集三条，用「按顺序消费」的队列
 * 容易因为实际请求顺序变化而错位，所以这里按路径分别给固定应答。
 */
function stubFetch(models: unknown[]): void {
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    let payload: unknown;
    if (path.includes("/repositories")) {
      payload = envelope({ total: 1, page: 1, size: 100, items: [REPOSITORY] });
    } else if (path.includes("/models")) {
      payload = envelope({ total: models.length, items: models });
    } else if (path.includes("/datasets")) {
      payload = envelope({ total: 0, items: [] });
    } else {
      payload = envelope(null);
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(payload),
    } as unknown as Response);
  });
}

describe("PredictPage —— 模型下拉默认只显示最近一批", () => {
  it("默认只列最近一批训练的模型，并说明收起了几条", async () => {
    stubFetch([
      model({ id: 11, trained_at: "2026-11-01T08:00:00", batch_id: "b1" }),
      model({
        id: 12,
        name: "dnn-7-12",
        model_type: "dnn",
        trained_at: "2026-11-20T08:00:00",
        batch_id: "b2",
        auc: 0.91,
      }),
    ]);
    renderWithState(<PredictPage />, { repo: 7 });

    // 默认选中的是新一批的模型
    expect(await screen.findByText(/深度神经网络 · 12 · 本仓库/)).toBeTruthy();
    // 旧批次的那条不出现，但页面要说清有几条被收起，别让人以为模型没了
    expect(screen.queryByText(/逻辑回归 · 11 · 本仓库/)).toBeNull();
    expect(screen.getByText(/已收起 1 条/)).toBeTruthy();
  });

  it("打开「显示历史模型」后能选到更早的那批", async () => {
    const user = userEvent.setup();
    stubFetch([
      model({ id: 11, trained_at: "2026-11-01T08:00:00", batch_id: "b1" }),
      model({
        id: 12,
        name: "dnn-7-12",
        model_type: "dnn",
        trained_at: "2026-11-20T08:00:00",
        batch_id: "b2",
        auc: 0.91,
      }),
    ]);
    renderWithState(<PredictPage />, { repo: 7 });

    await screen.findByText(/深度神经网络 · 12 · 本仓库/);
    await user.click(screen.getByRole("switch", { name: "显示历史模型" }));

    await user.click(screen.getByRole("combobox", { name: "选择模型" }));
    expect(await screen.findByText(/逻辑回归 · 11 · 本仓库/)).toBeTruthy();
    // 收起提示随开关消失
    expect(screen.queryByText(/已收起/)).toBeNull();
  });

  it("别的仓库新训的模型不会把当前仓库的模型藏起来", async () => {
    stubFetch([
      // 当前仓库就这批，虽然更早，但仍是本仓库最新的
      model({ id: 11, repository_id: 7, trained_at: "2026-11-01T08:00:00", batch_id: "b1" }),
      // 另一个仓库刚训完，时间更新
      model({
        id: 21,
        name: "xgboost-9-21",
        model_type: "xgboost",
        repository_id: 9,
        trained_at: "2026-11-25T08:00:00",
        batch_id: "b3",
      }),
    ]);
    renderWithState(<PredictPage />, { repo: 7 });

    // 本仓库的模型排在前面并被选中
    expect(await screen.findByText(/逻辑回归 · 11 · 本仓库/)).toBeTruthy();
    // 两个仓库各自只有一批，所以没有可收起的
    expect(screen.queryByText(/已收起/)).toBeNull();
  });
});
