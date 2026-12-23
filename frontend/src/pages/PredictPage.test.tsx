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
function stubFetch(
  models: unknown[],
  options?: { repos?: unknown[]; upload?: unknown },
): void {
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    let payload: unknown;
    if (path.includes("/predictions/upload")) {
      payload = envelope(
        options?.upload ?? {
          model_run_id: 11,
          model_name: "logistic-7-11",
          feature_set: "kamei14",
          predicted: 2,
          skipped: 1,
          high_risk: 1,
          rows: [
            { commit_hash: "a".repeat(40), risk_probability: 0.9, risk_level: "HIGH" },
            { commit_hash: "b".repeat(40), risk_probability: 0.2, risk_level: "LOW" },
          ],
        },
      );
    } else if (path.includes("/repositories")) {
      payload = envelope({
        total: (options?.repos ?? [REPOSITORY]).length,
        page: 1,
        size: 100,
        items: options?.repos ?? [REPOSITORY],
      });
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

describe("PredictPage —— 未标注仓库与 CSV 结果", () => {
  it("切换到「没打标签的仓库」后只列出未标注仓库", async () => {
    const user = userEvent.setup();
    stubFetch([model()], {
      repos: [
        { ...REPOSITORY, id: 7, labeled_commits: 500 },
        {
          ...REPOSITORY,
          id: 8,
          url: "https://github.com/a/unlabeled",
          labeled_commits: 0,
          skip_labeling: true,
        },
      ],
    });
    renderWithState(<PredictPage />, { repo: 7 });

    await user.click(screen.getByRole("button", { name: "没打标签的仓库" }));
    await user.click(await screen.findByRole("combobox", { name: "预测目标仓库" }));

    expect(await screen.findByText(/a\/unlabeled/)).toBeTruthy();
    // 已标注的仓库不出现在未标注列表里（模型下拉仍会显示本仓库名，故按仓库选项文案判断）
    expect(screen.queryByText(/eclipse-jgit\/jgit · 600 条提交未标注/)).toBeNull();
  });

  it("没有未标注仓库时显示空态并禁用预测按钮", async () => {
    const user = userEvent.setup();
    stubFetch([model()], { repos: [{ ...REPOSITORY, labeled_commits: 500 }] });
    renderWithState(<PredictPage />, { repo: 7 });

    await user.click(screen.getByRole("button", { name: "没打标签的仓库" }));

    expect(await screen.findByText("还没有已解析、未标注的仓库")).toBeTruthy();
    expect(screen.getByText("没有可预测的仓库")).toBeTruthy();
    const button = screen.getByText("开始预测").closest("button");
    expect(button?.hasAttribute("disabled")).toBe(true);
  });

  it("上传 CSV 预测后展示汇总与「有缺陷 / 无缺陷」结论", async () => {
    const user = userEvent.setup();
    stubFetch([model()]);
    renderWithState(<PredictPage />, { repo: 7 });
    // 等模型默认选择就绪，避免「开始预测」按钮仍是禁用态
    await screen.findByText(/逻辑回归 · 11 · 本仓库/);

    await user.click(screen.getByRole("button", { name: "上传 CSV" }));
    const file = new File(["commit_hash,f1_ns\n" + "a".repeat(40) + ",1\n"], "predict.csv", {
      type: "text/csv",
    });
    await user.upload(screen.getByLabelText("选择待预测 CSV"), file);
    await user.click(screen.getByRole("button", { name: "开始预测" }));

    const summary = await screen.findByTestId("csv-result-summary");
    expect(summary.textContent).toContain("已预测 2 条，跳过 1 条");
    expect(summary.textContent).toContain("其中 1 条判定为有缺陷");
    expect(await screen.findAllByText("有缺陷")).toBeTruthy();
    expect(screen.getAllByText("无缺陷").length).toBeGreaterThan(0);
  });
});
