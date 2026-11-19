// @vitest-environment jsdom
import { App as AntApp } from "antd";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PublicDatasetView } from "./PublicDatasetView";

const DATASET = {
  id: 3,
  dataset_key: "kamei-demo",
  name: "Kamei 演示集",
  source_url: null,
  label_scheme: "binary",
  sample_count: 2,
  quality_note: "导入 2 条样本",
  imported_at: "2026-11-19T10:00:00",
};

function stubApi() {
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    let data: unknown = null;
    if (path.includes("/sample-stats")) {
      data = {
        total: 2,
        labeled: 2,
        defects: 1,
        positive_rate: 0.5,
        duplicates: 0,
        missing: 0,
        inconsistent: 0,
        last_cleaning_at: null,
      };
    } else if (path.includes("/label-stats")) {
      data = {
        granularity: "year",
        buckets: [{ period: "2020", total: 2, labeled: 2, defects: 1, positive_rate: 0.5 }],
      };
    } else if (path.includes("/feature-distribution")) {
      data = {
        feature: "NS",
        stage: "before",
        available: true,
        reason: null,
        total: 2,
        bins: [{ from: 1, to: 3, count: 2 }],
      };
    } else if (path.includes("/samples")) {
      data = {
        total: 2,
        page: 1,
        size: 20,
        items: [
          { commit_hash: "aaa111", label: true, committed_at: "2020-01-01T00:00:00", features: { NS: 3 } },
          { commit_hash: "bbb222", label: false, committed_at: "2021-01-01T00:00:00", features: { NS: 1 } },
        ],
      };
    } else if (path.includes("/datasets")) {
      data = { total: 1, items: [DATASET] };
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      headers: { get: () => "application/json" },
      json: () => Promise.resolve({ code: 0, message: "ok", traceId: "t", data }),
    });
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("公开数据集视图", () => {
  it("展示统计、样本与按年正例率", async () => {
    stubApi();
    render(
      <AntApp>
        <PublicDatasetView />
      </AntApp>,
    );

    const options = { timeout: 8000 };
    expect(await screen.findByText("aaa111", {}, options)).toBeTruthy();
    expect((await screen.findAllByText("50.0%", {}, options)).length).toBeGreaterThan(0);
    expect((await screen.findAllByText("缺陷", {}, options)).length).toBeGreaterThan(0);
    expect((await screen.findAllByText("无缺陷", {}, options)).length).toBeGreaterThan(0);
  });
});
