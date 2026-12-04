import { describe, expect, it } from "vitest";

import type { Repository } from "../api/types";
import {
  REPO_MILESTONE_WEIGHTS,
  repoMilestones,
  repoProgressPercent,
} from "./repositoryProgress";

/** 造一个已完成解析、有样本的仓库。 */
function repo(overrides: Partial<Repository> = {}): Repository {
  return {
    id: 1,
    url: "https://github.com/acme/demo.git",
    default_branch: "main",
    max_commits: 200,
    status: "DONE",
    commits: 200,
    high_risk_commits: 12,
    created_at: "2026-11-01T00:00:00+00:00",
    last_analyzed_at: "2026-11-01T01:00:00+00:00",
    stage: null,
    progress_done: 200,
    progress_total: 200,
    progress_percent: 100,
    progress_updated_at: null,
    threshold: 0.5,
    ...overrides,
  };
}

describe("repoMilestones", () => {
  it("权重合计 100，否则百分比永远到不了满值", () => {
    const total = Object.values(REPO_MILESTONE_WEIGHTS).reduce((a, b) => a + b, 0);
    expect(total).toBe(100);
  });

  it("只有三步：分析只管接入、解析、样本", () => {
    const milestones = repoMilestones(repo());
    expect(milestones.map((item) => item.key)).toEqual([
      "repository",
      "analyzed",
      "samples",
    ]);
    // 训练与预测是用户在别的页面主动做的事，不该算进分析进度
    expect(milestones.some((item) => item.key === "training")).toBe(false);
    expect(milestones.some((item) => item.key === "predicted")).toBe(false);
  });

  it("刚接入、还没解析的仓库只完成第一步", () => {
    const milestones = repoMilestones(
      repo({ status: "QUEUED", commits: 0, high_risk_commits: 0 }),
    );
    expect(milestones.map((item) => item.done)).toEqual([true, false, false]);
    expect(repoProgressPercent(milestones)).toBe(REPO_MILESTONE_WEIGHTS.repository);
  });

  it("解析完成且有样本就是满格，不再等训练和预测", () => {
    const milestones = repoMilestones(repo());
    expect(repoProgressPercent(milestones)).toBe(100);
    expect(milestones.every((item) => item.done)).toBe(true);
  });

  it("解析中时样本不算就绪", () => {
    const milestones = repoMilestones(repo({ status: "RUNNING", commits: 0 }));
    expect(milestones.find((m) => m.key === "analyzed")?.done).toBe(false);
    expect(milestones.find((m) => m.key === "samples")?.done).toBe(false);
  });

  it("失败的仓库不会因为 commits 残留而算成已完成解析", () => {
    const milestones = repoMilestones(
      repo({ status: "FAILED", commits: 40, high_risk_commits: 0 }),
    );
    expect(milestones.find((m) => m.key === "analyzed")?.done).toBe(false);
    // 失败前已入库的样本仍然算数，这部分数据是有效的
    expect(milestones.find((m) => m.key === "samples")?.done).toBe(true);
  });

  it("已取消但保住了样本的仓库同样保留样本进度", () => {
    const milestones = repoMilestones(repo({ status: "CANCELED", commits: 300 }));
    expect(milestones.find((m) => m.key === "analyzed")?.done).toBe(false);
    expect(milestones.find((m) => m.key === "samples")?.done).toBe(true);
  });
});
