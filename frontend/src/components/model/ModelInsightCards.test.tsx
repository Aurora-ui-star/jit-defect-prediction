// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { MultiModelCompareCard } from "./ModelInsightCards";
import type { ModelRun } from "../../api/models";

afterEach(cleanup);

function model(overrides: Partial<ModelRun>): ModelRun {
  return {
    id: 1,
    name: "logistic-7-abc123",
    model_type: "logistic",
    feature_set: "kamei14",
    trained_at: "2026-12-04T13:21:00",
    auc: 0.857,
    f1: 0.61,
    precision: 0.57,
    recall: 0.66,
    mcc: 0.5,
    recall_at_20pct_loc: 0.294,
    popt: 0.624,
    threshold: 0.5,
    is_active: false,
    repository_id: 7,
    dataset_key: null,
    batch_id: "abc123",
    evaluated_at: "2026-12-04T13:30:00",
    ...overrides,
  };
}

describe("MultiModelCompareCard", () => {
  it("已评估的模型正常显示指标", () => {
    render(
      <MultiModelCompareCard
        models={[
          model({ id: 1, name: "logistic-7-aaa111" }),
          model({
            id: 2,
            name: "random_forest-7-aaa111",
            model_type: "random_forest",
            auc: 0.837,
          }),
        ]}
        selected={[1, 2]}
      />,
    );

    expect(screen.getByText("0.857")).toBeTruthy();
    expect(screen.getByText("0.837")).toBeTruthy();
  });

  it("未评估的模型显示「待评估」，不显示库里残留的指标值", () => {
    // 训练只产出模型、不算指标。若这里直接读 auc，界面上方表格写「待评估」、
    // 下方对比却给出 AUC，两处说法相反，而数字更让人相信——
    // 用户会拿一组没确认过的数去下结论。
    render(
      <MultiModelCompareCard
        models={[
          model({ id: 1, name: "logistic-7-bbb222", evaluated_at: null }),
          model({
            id: 2,
            name: "random_forest-7-bbb222",
            model_type: "random_forest",
            evaluated_at: "2026-12-04T13:30:00",
          }),
        ]}
        selected={[1, 2]}
      />,
    );

    // 已评估那条的数值照常显示，未评估那条整列都是「待评估」
    expect(screen.getByText("0.857")).toBeTruthy();
    const pending = screen.getAllByText("待评估");
    // 六项指标各一格
    expect(pending.length).toBe(6);
    expect(screen.getByText(/其中 1 个还没评估，指标留空/)).toBeTruthy();
  });

  it("全部未评估时不出现任何指标数字", () => {
    render(
      <MultiModelCompareCard
        models={[
          model({ id: 1, name: "logistic-7-ccc333", evaluated_at: null }),
          model({
            id: 2,
            name: "random_forest-7-ccc333",
            model_type: "random_forest",
            evaluated_at: null,
          }),
        ]}
        selected={[1, 2]}
      />,
    );

    // 0.857 / 0.294 这些存值一个都不该露出来
    expect(screen.queryByText("0.857")).toBeNull();
    expect(screen.queryByText("0.294")).toBeNull();
  });
});
