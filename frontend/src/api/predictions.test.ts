import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiGet, asApiError } from "./client";
import { buildListQuery, fetchRiskPredictions } from "./predictions";

/** 替换全局 fetch，返回记录到的请求地址列表。 */
function stubFetch(payload: unknown, init: { ok?: boolean; status?: number } = {}): string[] {
  const calls: string[] = [];
  const fake = (url: string): Promise<Response> => {
    calls.push(url);
    const response = {
      ok: init.ok ?? true,
      status: init.status ?? 200,
      json: () => Promise.resolve(payload),
    };
    return Promise.resolve(response as unknown as Response);
  };
  vi.stubGlobal("fetch", fake);
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("buildListQuery", () => {
  it("空查询不产生任何参数", () => {
    expect(buildListQuery({})).toBe("");
  });

  it("按下发值拼出排序与筛选参数", () => {
    expect(buildListQuery({ sort: "risk_desc", risk_level: "HIGH" })).toBe(
      "sort=risk_desc&risk_level=HIGH",
    );
  });

  it("分页参数为 0 时也要保留（不能当成未设置）", () => {
    expect(buildListQuery({ page: 0, size: 20 })).toBe("page=0&size=20");
  });

  it("不传的筛选条件不生成空串，避免后端枚举校验失败", () => {
    const query = buildListQuery({ page: 1 });
    expect(query).toBe("page=1");
    expect(query).not.toContain("risk_level");
    expect(query).not.toContain("sort");
  });
});

describe("fetchRiskPredictions", () => {
  it("拼出带查询串的 API-03 路径", async () => {
    const calls = stubFetch({ code: 0, message: "ok", data: null, traceId: "t" });
    await fetchRiskPredictions(7, { sort: "risk_desc", page: 2, size: 20 });
    expect(calls).toHaveLength(1);
    expect(calls[0]).toBe("/api/v1/repositories/7/predictions?sort=risk_desc&page=2&size=20");
  });

  it("无查询参数时不追加问号", async () => {
    const calls = stubFetch({ code: 0, message: "ok", data: null, traceId: "t" });
    await fetchRiskPredictions(3);
    expect(calls[0]).toBe("/api/v1/repositories/3/predictions");
  });

  it("正常时返回信封里的 data", async () => {
    const page = {
      total: 2,
      page: 1,
      size: 20,
      model_run_id: 3,
      items: [],
    };
    stubFetch({ code: 0, message: "ok", data: page, traceId: "t" });
    await expect(fetchRiskPredictions(1)).resolves.toEqual(page);
  });

  it("分析未完成时抛出带 PREDICTION_NOT_READY 的 ApiError", async () => {
    stubFetch(
      { code: "PREDICTION_NOT_READY", message: "预测结果尚未就绪", data: null, traceId: "t" },
      { ok: false, status: 409 },
    );
    await expect(fetchRiskPredictions(1)).rejects.toMatchObject({
      name: "ApiError",
      code: "PREDICTION_NOT_READY",
    });
  });
});

describe("apiGet", () => {
  it("code 非 0 时抛错并保留错误码", async () => {
    stubFetch({ code: "REPOSITORY_NOT_FOUND", message: "仓库不存在", data: null, traceId: "t" });
    await expect(apiGet("/repositories/999/predictions")).rejects.toBeInstanceOf(ApiError);
    await expect(apiGet("/repositories/999/predictions")).rejects.toMatchObject({
      code: "REPOSITORY_NOT_FOUND",
      message: "仓库不存在",
    });
  });

  it("HTTP 失败但信封无 message 时回落到状态码提示", async () => {
    stubFetch({ code: "UNKNOWN", message: "", data: null, traceId: "t" }, { ok: false, status: 500 });
    await expect(apiGet("/health")).rejects.toMatchObject({ message: "HTTP 500" });
  });
});

describe("asApiError", () => {
  it("ApiError 原样返回", () => {
    const original = new ApiError("COMMIT_NOT_FOUND", "提交不存在");
    expect(asApiError(original)).toBe(original);
  });

  it("普通 Error 转成错误码为空的 ApiError", () => {
    const converted = asApiError(new TypeError("Failed to fetch"));
    expect(converted).toBeInstanceOf(ApiError);
    expect(converted.code).toBe("");
    expect(converted.message).toBe("Failed to fetch");
  });

  it("非 Error 抛出物也能转换，不丢信息", () => {
    expect(asApiError("boom").message).toBe("boom");
  });
});
