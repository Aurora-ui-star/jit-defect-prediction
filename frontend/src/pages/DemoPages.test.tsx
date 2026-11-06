// @vitest-environment jsdom
import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { EvaluationPage, PredictPage } from "./ConsolePlaceholders";
import { DEMO_MODELS, demoEvaluationAt } from "../demo/mockConsoleData";
import { renderWithState } from "../test/consoleTestUtils";

afterEach(cleanup);

describe("演示模式页面", () => {
  it("评估页展示阈值、指标和可重算结果", () => {
    renderWithState(<EvaluationPage />, { view: "evaluation", demo: true });

    expect(screen.getByText("演示模型：XGBoost")).toBeTruthy();
    expect(screen.getAllByText("AUC").length).toBeGreaterThan(0);
    expect(screen.getByRole("slider", { name: "缺陷阈值" })).toBeTruthy();
    expect(screen.getByText("TP 4")).toBeTruthy();
  });

  it("评估阈值改变会重算 F1 与 Precision", () => {
    const low = demoEvaluationAt(0.4);
    const high = demoEvaluationAt(0.8);
    expect(low.precision).not.toBe(high.precision);
    expect(low.recall).toBeGreaterThan(high.recall);
  });

  it("预测页可选择模型并展示概率与标签", async () => {
    renderWithState(<PredictPage />, { view: "predict", demo: true });

    await userEvent.click(screen.getByRole("button", { name: "运行预测" }));

    expect(await screen.findByText("预测结果")).toBeTruthy();
    expect(screen.getAllByText("引入缺陷").length).toBeGreaterThan(0);
    expect(screen.getByText("abc1234def")).toBeTruthy();
    expect(screen.getAllByText(/本仓库模型/).length).toBeGreaterThan(0);
  });

  it("集中式样例数据包含 8 个模型", () => {
    expect(DEMO_MODELS).toHaveLength(8);
  });
});
