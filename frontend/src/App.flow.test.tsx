// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";

const REPO = {
  id: 7,
  url: "https://github.com/psf/requests.git",
  default_branch: "main",
  max_commits: 300,
  status: "DONE",
  commits: 300,
  high_risk_commits: 10,
  created_at: "2026-10-29T08:20:00+00:00",
  last_analyzed_at: "2026-10-29T08:21:00+00:00",
  stage: null,
  progress_done: 300,
  progress_total: 300,
  progress_percent: 100,
  progress_updated_at: null,
};

const MODEL = {
  id: 1,
  name: "random_forest-7-1",
  model_type: "random_forest",
  feature_set: "kamei14",
  trained_at: "2026-10-29T08:25:00+00:00",
  auc: 0.81,
  f1: 0.6,
  precision: 0.58,
  mcc: 0.42,
  recall_at_20pct_loc: 0.4,
  popt: 0.62,
  is_active: true,
  repository_id: 7,
  scope: "repo",
};

function envelope(data: unknown): unknown {
  return { code: 0, message: "ok", data, traceId: "flow" };
}

function stubFlowFetch(): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    calls.push(path);
    let payload: unknown = envelope(null);

    if (path.includes("/health")) {
      payload = envelope({ status: "ok", database: "ok", version: "0.1.0", app: "jit" });
    } else if (path.includes("/repositories?")) {
      payload = envelope({ total: 1, page: 1, size: 20, items: [REPO] });
    } else if (path.includes("/repositories/7/predictions")) {
      payload = envelope({
        total: 1,
        page: 1,
        size: 20,
        model_run_id: 1,
        items: [
          {
            commit_hash: "abc1234def",
            author: "Reviewer",
            committed_at: "2026-10-28T10:00:00+00:00",
            risk_probability: 0.91,
            risk_level: "HIGH",
          },
        ],
      });
    } else if (path.includes("/models")) {
      payload = envelope({ total: 1, items: [MODEL] });
    } else if (path.includes("/commits/abc1234def/szz")) {
      payload = envelope({
        commit_hash: "abc1234def",
        labeled: true,
        is_defect_introducing: true,
        defect_type: "功能缺陷",
        fix_commits: [
          {
            commit_hash: "fix123456789",
            committed_at: "2026-10-29T10:00:00+00:00",
            author: "Fixer",
            changed_lines: 8,
          },
        ],
      });
    } else if (path.includes("/commits/abc1234def")) {
      payload = envelope({
        commit_hash: "abc1234def",
        author: "Reviewer",
        committed_at: "2026-10-28T10:00:00+00:00",
        lines_added: 8,
        lines_deleted: 1,
        files_changed: 1,
        risk_probability: 0.91,
        risk_level: "HIGH",
        features: { f3_nf: 1, f6_ld: 8, f4_entropy: 0.4 },
        top_factors: [
          {
            feature: "NF 修改文件数",
            value: 1,
            contribution: 0.4,
            description: "改动集中在单个文件",
          },
        ],
        fix_suggestions: [],
        fix_suggestion_note: "当前为演示数据，不生成建议",
      });
    } else if (path.includes("/repositories/7/samples?")) {
      payload = envelope({
        total: 1,
        page: 1,
        size: 20,
        items: [
          {
            commit_hash: "abc1234def",
            author: "Reviewer",
            committed_at: "2026-10-28T10:00:00+00:00",
            label: true,
            features: { f3_nf: 1 },
          },
        ],
      });
    } else if (path.includes("/repositories/7/sample-stats")) {
      payload = envelope({
        total: 1,
        labeled: 1,
        defects: 1,
        positive_rate: 1,
        duplicates: 0,
        missing: 0,
        inconsistent: 0,
        last_cleaning_at: null,
      });
    } else if (path.includes("/repositories/7/label-stats")) {
      payload = envelope({
        granularity: "year",
        buckets: [
          { period: "2026", total: 1, labeled: 1, defects: 1, positive_rate: 1 },
        ],
      });
    } else if (path.includes("/feature-distribution")) {
      payload = envelope({
        feature: "f7_lt",
        stage: path.includes("stage=after") ? "after" : "before",
        available: path.includes("stage=before"),
        reason: path.includes("stage=after") ? "尚未执行清洗" : null,
        total: path.includes("stage=before") ? 1 : 0,
        bins: path.includes("stage=before") ? [{ from: 0, to: 1, count: 1 }] : [],
      });
    }

    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(payload),
      headers: { get: () => null },
    } as unknown as Response);
  });
  return calls;
}

beforeEach(() => {
  vi.stubEnv("VITE_AUTH_ENABLED", "false");
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("前端主链路", () => {
  it("仓库 → 风险 → 详情 → 数据集 → 模型评估保持上下文", async () => {
    // Vitest 的冷启动转换对大页面模块偶发明显延迟；先预热主链路用到的全部
    // 懒加载 chunk，让本用例验证路由与上下文，而不是把加载抖动误当成页面缺陷。
    await Promise.all([
      import("./pages/RiskListPage"),
      import("./pages/CommitDetailPage"),
      import("./pages/DatasetPage"),
      import("./pages/EvaluationPage"),
    ]);
    const findHeading = (name: string) =>
      screen.findByRole("heading", { name }, { timeout: 5000 });
    const findText = (text: string) =>
      screen.findByText(text, {}, { timeout: 5000 });
    const calls = stubFlowFetch();
    render(<App />);

    expect(await findHeading("仓库管理")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /^风险提交/ }));
    expect(await findHeading("风险提交列表")).toBeTruthy();
    // 概览卡「本页最可疑」与表格里的概率条都会显示 91%，用 findAll 避免歧义
    expect((await screen.findAllByText("91%", {}, { timeout: 5000 })).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByText("查看详情"));
    expect(await findHeading("提交详情")).toBeTruthy();
    expect(await findText("功能缺陷")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /^数据集/ }));
    expect(await findHeading("数据集")).toBeTruthy();
    expect(await findText("100.0%")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "公开数据集" }));
    expect(screen.getByText("上传公开数据集")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /^模型评估与管理/ }));
    await waitFor(() =>
      expect(new URLSearchParams(window.location.search).get("view")).toBe("evaluation"),
    );
    expect(await findHeading("模型评估与管理")).toBeTruthy();
    expect(await findText("随机森林")).toBeTruthy();

    expect(calls.some((path) => path.includes("/repositories/7/predictions"))).toBe(true);
    expect(calls.some((path) => path.includes("/commits/abc1234def/szz"))).toBe(true);
    expect(calls.some((path) => path.includes("/repositories/7/sample-stats"))).toBe(true);
    await waitFor(() =>
      expect(new URLSearchParams(window.location.search).get("repo")).toBe("7"),
    );
    // CI 同时跑 47 个测试文件时，整条主链路的 jsdom 渲染可能超过 30 秒；
    // 90 秒只用于避免慢机被误判为卡死，不改变任何业务断言。
  }, 90000);
});
