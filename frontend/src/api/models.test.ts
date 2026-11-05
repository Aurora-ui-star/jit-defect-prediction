import { describe, expect, it } from "vitest";

import { findModelById, modelLabel } from "./models";

describe("modelLabel", () => {
  it("把已注册的模型键名翻成中文", () => {
    expect(modelLabel("random_forest")).toBe("随机森林");
    expect(modelLabel("dnn")).toBe("深度神经网络");
    expect(modelLabel("transformer")).toBe("Transformer");
  });

  it("未收录的键名原样返回，不猜", () => {
    expect(modelLabel("some_new_model")).toBe("some_new_model");
  });
});

describe("findModelById", () => {
  const models = [
    { id: 1, model_type: "logistic" },
    { id: 3, model_type: "random_forest" },
  ] as Parameters<typeof findModelById>[0];

  it("命中时返回对应模型", () => {
    expect(findModelById(models, 3)?.model_type).toBe("random_forest");
  });

  it("id 为 null 时返回 null", () => {
    expect(findModelById(models, null)).toBeNull();
  });

  it("列表里没有该 id 时返回 null，而不是抛错", () => {
    expect(findModelById(models, 99)).toBeNull();
  });

  it("空列表不会报错", () => {
    expect(findModelById([], 1)).toBeNull();
  });
});
