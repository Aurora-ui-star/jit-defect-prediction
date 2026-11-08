import { afterEach, describe, expect, it, vi } from "vitest";

import { exportSamples } from "./samples";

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
});
