// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { EvaluationPage, PredictPage } from "./ConsolePlaceholders";

afterEach(cleanup);

describe("未就绪页面", () => {
  it("评估页明确缺少阈值接口，且不提供必然失败的操作按钮", () => {
    render(<EvaluationPage />);

    expect(screen.getByRole("heading", { name: "模型评估" })).toBeTruthy();
    expect(screen.getByText(/PUT \/repositories\/\{id\}\/threshold/)).toBeTruthy();
    expect(screen.getByText(/不会用示例数据代替真实结果/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("预测页明确缺少跨仓库预测接口，并列出当前可用能力", () => {
    render(<PredictPage />);

    expect(screen.getByRole("heading", { name: "预测" })).toBeTruthy();
    expect(screen.getByText(/POST \/predictions\/run/)).toBeTruthy();
    expect(screen.getByText(/风险提交列表/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
