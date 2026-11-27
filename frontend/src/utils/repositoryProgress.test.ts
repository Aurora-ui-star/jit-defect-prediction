import { describe, expect, it } from "vitest";

import type { Repository } from "../api/types";
import {
  EMPTY_MODEL_SUMMARY,
  REPO_MILESTONE_WEIGHTS,
  repoMilestones,
  repoProgressPercent,
} from "./repositoryProgress";

/** 造一个已完成解析、有样本、有缺陷的仓库。 */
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

  it("刚接入、还没解析的仓库只完成第一步", () => {
    const milestones = repoMilestones(
      repo({ status: "QUEUED", commits: 0, high_risk_commits: 0 }),
    );
    expect(milestones.map((item) => item.done)).toEqual([
      true,
      false,
      false,
      false,
      false,
      false,
      false,
    ]);
    expect(repoProgressPercent(milestones)).toBe(REPO_MILESTONE_WEIGHTS.repository);
  });

  it("解析完成且有样本，但没训练过模型时停在样本这一步", () => {
    const milestones = repoMilestones(
      repo({ status: "DONE", commits: 200, high_risk_commits: 0 }),
      EMPTY_MODEL_SUMMARY,
    );
    expect(repoProgressPercent(milestones)).toBe(
      REPO_MILESTONE_WEIGHTS.repository +
        REPO_MILESTONE_WEIGHTS.analyzed +
        REPO_MILESTONE_WEIGHTS.samples,
    );
    // 没训练过却显示已完成预测，说明判定串了
    expect(milestones.find((m) => m.key === "training")?.done).toBe(false);
    expect(milestones.find((m) => m.key === "predicted")?.done).toBe(false);
  });

  it("训练、指标、生效、预测都到位时进度为 100", () => {
    const milestones = repoMilestones(repo(), {
      count: 2,
      hasMetrics: true,
    });
    expect(repoProgressPercent(milestones)).toBe(100);
    expect(milestones.every((item) => item.done)).toBe(true);
  });

  it("模型有记录但没算出 AUC 时，训练完成而指标未就绪", () => {
    const milestones = repoMilestones(repo(), {
      count: 1,
      hasMetrics: false,
    });
    expect(milestones.find((m) => m.key === "training")?.done).toBe(true);
    expect(milestones.find((m) => m.key === "metrics")?.done).toBe(false);
  });

  it("失败的仓库不会因为 commits 残留而算成已完成解析", () => {
    const milestones = repoMilestones(
      repo({ status: "FAILED", commits: 40, high_risk_commits: 0 }),
    );
    expect(milestones.find((m) => m.key === "analyzed")?.done).toBe(false);
    // 失败前已入库的样本仍然算数，这部分数据是有效的
    expect(milestones.find((m) => m.key === "samples")?.done).toBe(true);
  });
});
