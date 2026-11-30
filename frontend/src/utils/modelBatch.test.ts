import { describe, expect, it } from "vitest";

import type { ModelRun } from "../api/models";

import { findLatestBatch, isFromLatestBatch, latestIdsByTarget } from "./modelBatch";

function model(overrides: Partial<ModelRun> & { id: number }): ModelRun {
  return {
    name: `m-${overrides.id}`,
    model_type: "logistic",
    feature_set: "kamei14",
    trained_at: "2026-11-01T08:00:00",
    auc: 0.8,
    f1: null,
    precision: null,
    recall: null,
    mcc: null,
    recall_at_20pct_loc: null,
    popt: null,
    threshold: null,
    is_active: false,
    ...overrides,
  };
}

describe("findLatestBatch —— 最近一批的判定", () => {
  it("同一批训练的模型一起算最近，不会因为时间戳差一秒就漏掉", () => {
    const models = [
      model({ id: 1, batch_id: "b2", trained_at: "2026-11-20T08:00:00" }),
      model({ id: 2, batch_id: "b2", trained_at: "2026-11-20T08:00:01" }),
      model({ id: 3, batch_id: "b1", trained_at: "2026-11-01T08:00:00" }),
    ];
    const latest = findLatestBatch(models);

    expect(latest?.batchId).toBe("b2");
    expect(isFromLatestBatch(models[0], latest)).toBe(true);
    expect(isFromLatestBatch(models[1], latest)).toBe(true);
    expect(isFromLatestBatch(models[2], latest)).toBe(false);
  });

  it("老数据没有批次号时按训练时间比对", () => {
    const models = [
      model({ id: 1, trained_at: "2026-11-01T08:00:00" }),
      model({ id: 2, trained_at: "2026-11-20T08:00:00" }),
    ];
    const latest = findLatestBatch(models);

    expect(latest?.batchId).toBeNull();
    expect(isFromLatestBatch(models[1], latest)).toBe(true);
    expect(isFromLatestBatch(models[0], latest)).toBe(false);
  });

  it("都没有训练时间时返回 null，调用方据此不过滤", () => {
    expect(findLatestBatch([model({ id: 1, trained_at: null })])).toBeNull();
    expect(findLatestBatch([])).toBeNull();
  });
});

describe("latestIdsByTarget —— 按训练目标分别算", () => {
  it("别的仓库新训的模型不会让本仓库的模型变成历史", () => {
    const models = [
      model({ id: 1, repository_id: 7, batch_id: "b1", trained_at: "2026-11-01T08:00:00" }),
      model({ id: 2, repository_id: 9, batch_id: "b2", trained_at: "2026-11-25T08:00:00" }),
    ];
    const latest = latestIdsByTarget(models, (item) => `repo:${item.repository_id}`);

    expect([...(latest.get("repo:7") ?? [])]).toEqual([1]);
    expect([...(latest.get("repo:9") ?? [])]).toEqual([2]);
  });

  it("某个目标没有训练时间时给出空集合，而不是把它的模型全判成历史", () => {
    const models = [model({ id: 1, repository_id: 7, trained_at: null })];
    const latest = latestIdsByTarget(models, (item) => `repo:${item.repository_id}`);

    expect(latest.get("repo:7")?.size).toBe(0);
  });
});
