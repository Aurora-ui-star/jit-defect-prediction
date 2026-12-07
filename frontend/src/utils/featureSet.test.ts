import { describe, expect, it } from "vitest";

import { FEATURE_SET_LABELS, featureSetChoicesFor, featureSetLabel } from "./featureSet";

describe("featureSetChoicesFor —— 只提供接入时勾选的那几档", () => {
  it("勾一档就只给一档", () => {
    const choices = featureSetChoicesFor(["kamei14"]);
    expect(choices.map((item) => item.value)).toEqual(["kamei14"]);
  });

  it("勾多档就都给出来，供训练页与数据集页切换", () => {
    const choices = featureSetChoicesFor(["kamei14", "kamei14+semantic"]);
    expect(choices.map((item) => item.value)).toEqual(["kamei14", "kamei14+semantic"]);
  });

  it("顺序按固定口径，不按勾选顺序——否则选项在自己跑", () => {
    const reversed = featureSetChoicesFor(["kamei14+semantic", "kamei14"]);
    expect(reversed.map((item) => item.value)).toEqual(["kamei14", "kamei14+semantic"]);
  });

  it("三档全勾时三档都在", () => {
    const choices = featureSetChoicesFor(["kamei14", "semantic", "kamei14+semantic"]);
    expect(choices).toHaveLength(3);
  });

  it("老仓库没有该字段、或空数组时兜底到 kamei14", () => {
    // 空着会让训练页一个选项都没有，比默认一档更糟
    for (const empty of [null, undefined, [], [""], ["  "]]) {
      expect(featureSetChoicesFor(empty).map((item) => item.value)).toEqual(["kamei14"]);
    }
  });

  it("认不出的值原样返回，不悄悄换成别的档", () => {
    const choices = featureSetChoicesFor(["some-future-set"]);
    expect(choices).toHaveLength(1);
    expect(choices[0].value).toBe("some-future-set");
    expect(choices[0].label).toBe("some-future-set");
  });

  it("已知档与未知档混在一起时都保留，已知的排在前面", () => {
    const choices = featureSetChoicesFor(["custom", "kamei14"]);
    expect(choices.map((item) => item.value)).toEqual(["kamei14", "custom"]);
  });

  it("返回的显示名与他人看到的说法一致", () => {
    expect(featureSetChoicesFor(["semantic"])[0].label).toBe(FEATURE_SET_LABELS.semantic);
  });
});

describe("featureSetLabel", () => {
  it("三档都有中文名", () => {
    expect(featureSetLabel("kamei14")).toBe("Kamei 14 维");
    expect(featureSetLabel("semantic")).toBe("代码语义");
    expect(featureSetLabel("kamei14+semantic")).toBe("Kamei 14 维 + 代码语义");
  });

  it("空值给横线，未收录的原样返回", () => {
    expect(featureSetLabel(null)).toBe("—");
    expect(featureSetLabel("custom")).toBe("custom");
  });
});
