import { afterEach, describe, expect, it, vi } from "vitest";

import {
  exportSamples,
  fetchFeatureDistribution,
  fetchSamples,
  fetchSampleStats,
  runCleaning,
} from "./samples";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("样本导出", () => {
  it("按仓库与特征集请求 CSV，并读取条数响应头", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        calls.push(String(url));
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: {
            get: (name: string) => {
              if (name === "content-type") return "text/csv";
              if (name === "content-disposition")
                return 'attachment; filename="samples_7.csv"';
              if (name === "x-sample-count") return "21";
              return null;
            },
          },
          blob: () => Promise.resolve(new Blob(["commit_hash\n"])),
        } as unknown as Response);
      }),
    );

    const result = await exportSamples(7, "kamei14+semantic");

    expect(calls[0]).toContain("/api/v1/repositories/7/samples/export");
    expect(calls[0]).toContain("feature_set=kamei14%2Bsemantic");
    expect(result.filename).toBe("samples_7.csv");
    expect(result.rowCount).toBe(21);
  });

  it("样本浏览、统计、分布与清洗都携带当前特征集", async () => {
    const calls: string[] = [];
    const bodies: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        calls.push(String(url));
        if (init?.body) bodies.push(JSON.parse(String(init.body)));
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ code: 0, message: "ok", data: {}, traceId: "t" }),
        } as unknown as Response);
      }),
    );

    await fetchSamples(7, { featureSet: "semantic" });
    await fetchSampleStats(7, "semantic");
    await fetchFeatureDistribution(7, "s12", "before", 10, "semantic");
    await runCleaning(7, ["dedupe"], "semantic");

    expect(calls[0]).toContain("feature_set=semantic");
    expect(calls[1]).toContain("feature_set=semantic");
    expect(calls[2]).toContain("feature_set=semantic");
    expect(calls[2]).toContain("feature=s12");
    expect(bodies[0]).toMatchObject({ steps: ["dedupe"], feature_set: "semantic" });
  });
});
