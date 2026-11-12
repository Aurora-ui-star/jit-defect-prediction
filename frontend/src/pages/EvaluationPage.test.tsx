// @vitest-environment jsdom
import { cleanup, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchModels } from "../api/models";
import {
  fetchRepositories,
  fetchRepository,
  updateThreshold,
} from "../api/repositories";
import { renderWithState } from "../test/consoleTestUtils";
import { EvaluationPage } from "./EvaluationPage";

vi.mock("../api/models", () => ({
  fetchModels: vi.fn(),
  modelLabel: (type: string) => type,
}));

vi.mock("../api/repositories", () => ({
  fetchRepositories: vi.fn(),
  fetchRepository: vi.fn(),
  updateThreshold: vi.fn(),
}));

const REPOSITORY = {
  id: 1,
  url: "https://github.com/octocat/Spoon-Knife",
  default_branch: "main",
  max_commits: 2000,
  status: "DONE" as const,
  created_at: "2026-10-18T10:00:00+08:00",
  last_analyzed_at: null,
};

const MODEL = {
  id: 7,
  name: "logistic-1-1",
  model_type: "logistic",
  feature_set: "kamei14",
  trained_at: null,
  auc: 0.81,
  f1: 0.62,
  precision: 0.58,
  recall: null,
  threshold: null,
  mcc: 0.47,
  recall_at_20pct_loc: 0.35,
  popt: 0.22,
  is_active: true,
  repository_id: 1,
};

/** 每个用例都要重设 mock：`mockResolvedValue` 会跨用例残留。 */
function arrange(models = [MODEL]) {
  vi.mocked(fetchRepositories).mockResolvedValue({
    total: 1,
    page: 1,
    size: 100,
    items: [REPOSITORY],
  } as never);
  vi.mocked(fetchRepository).mockResolvedValue({
    ...REPOSITORY,
    threshold_high: 0.7,
    threshold_medium: 0.3,
  } as never);
  vi.mocked(fetchModels).mockResolvedValue({ total: models.length, items: models } as never);
  vi.mocked(updateThreshold).mockResolvedValue({ regraded: 3 } as never);
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(cleanup);

describe("评估页（C8 指标随阈值重算）", () => {
  it("展示按阈值计算的 Recall 列，空值显示为破折号", async () => {
    arrange();
    renderWithState(<EvaluationPage />, { view: "evaluation", repo: 1 });

    // 列头与 Recall@20%LOC 区分开（antd 会额外渲染一份测量行，故用 AllBy）
    expect((await screen.findAllByText("Recall（阈值）")).length).toBeGreaterThan(0);
    // 历史记录 recall 为 null → 破折号，不显示 NaN
    await waitFor(() => expect(screen.getAllByText("—").length).toBeGreaterThan(0));
    expect(screen.queryByText("NaN")).toBeNull();
  });

  it("保存阈值后重新拉取模型，指标按新阈值刷新", async () => {
    arrange();
    renderWithState(<EvaluationPage />, { view: "evaluation", repo: 1 });

    await waitFor(() => expect(fetchModels).toHaveBeenCalledTimes(1));
    await screen.findByText("logistic-1-1");

    const save = screen.getByRole("button", { name: "保存阈值" });
    await userEvent.click(save);

    await waitFor(() => expect(updateThreshold).toHaveBeenCalledTimes(1));
    // 指标是读时重算的：不重新拉取就看不到变化
    await waitFor(() => expect(fetchModels).toHaveBeenCalledTimes(2));
  });
});
