import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchAlgorithms } from "./training";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("算法清单契约适配", () => {
  it("把后端 name/min/max 规范化为训练页使用的 key/label/step", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            code: 0,
            message: "ok",
            data: {
              total: 1,
              algorithms: [
                {
                  key: "random_forest",
                  name: "随机森林",
                  category: "classic",
                  description: "集成树模型",
                  params: [
                    {
                      name: "n_estimators",
                      type: "int",
                      default: 100,
                      min: 10,
                      max: 500,
                    },
                  ],
                },
              ],
            },
            traceId: "t",
          }),
      }),
    );

    const result = await fetchAlgorithms();

    expect(result.algorithms[0].params[0]).toEqual({
      key: "n_estimators",
      label: "树数量",
      type: "int",
      default: 100,
      min: 10,
      max: 500,
      step: 1,
      choices: null,
    });
  });
});
