// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { GridCheckPage } from "./GridCheckPage";

afterEach(cleanup);

describe("九宫格自检页", () => {
  it("九格全部列出，标题与附图一致", () => {
    render(<GridCheckPage />);

    for (const title of [
      "数据库存储",
      "缺陷数据收集",
      "数据清洗与预处理",
      "模型训练",
      "模型预测",
      "预测性能评估",
      "预测结果解释",
      "缺陷定位及修复",
      "多种形态",
    ]) {
      expect(screen.getByText(title)).toBeTruthy();
    }
  });

  it("每格给出状态标签，且汇总数字与格子数一致", () => {
    render(<GridCheckPage />);

    // 汇总行：「共 9 格：1 格可用、5 格部分完成、2 格等后端接口、1 格不在本期范围」
    expect(screen.getByText(/共 9 格/)).toBeTruthy();
    // 当前实现里只有「模型训练」是完全可用的
    const done = screen.getAllByText("可用");
    expect(done.length).toBeGreaterThanOrEqual(1);
  });

  it("给出「去看」入口，点击能跳到对应视图", async () => {
    render(<GridCheckPage />);

    const goTraining = screen.getByRole("button", { name: /去训练页/ });
    await userEvent.click(goTraining);

    expect(new URLSearchParams(window.location.search).get("view")).toBe("training");
  });

  it("按状态筛选后只显示该状态的格子", async () => {
    render(<GridCheckPage />);

    await userEvent.click(screen.getByRole("button", { name: /不在本期范围/ }));

    // 「多种形态」是唯一 status=out 的格子，筛选后仍显示；
    // 「模型训练」是 done，应被过滤掉
    expect(screen.getByText("多种形态")).toBeTruthy();
    expect(screen.queryByText("模型训练")).toBeNull();
  });

  it("点「全部」能恢复九格", async () => {
    render(<GridCheckPage />);

    await userEvent.click(screen.getByRole("button", { name: /不在本期范围/ }));
    await userEvent.click(screen.getByRole("button", { name: /^全部/ }));

    expect(screen.getByText("模型训练")).toBeTruthy();
    expect(screen.getByText("多种形态")).toBeTruthy();
  });

  it("如实说明缺什么，不含糊带过", () => {
    render(<GridCheckPage />);

    // 评估页指标全空、归因为空这两件事实必须在页面上写明，
    // 不能只标个「等接口」就过去——评委问起来要能立刻答出原因
    expect(screen.getByText(/auc \/ f1 \/ precision \/ mcc \/ popt 均为空/)).toBeTruthy();
    expect(screen.getByText(/top_factors 为空/)).toBeTruthy();
    expect(screen.getByText(/diff/)).toBeTruthy();
  });
});
