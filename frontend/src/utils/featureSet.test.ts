import { describe, expect, it } from "vitest";

import { FEATURE_SET_LABELS, featureSetChoicesFor, featureSetLabel } from "./featureSet";

describe("featureSetChoicesFor —— 仓库只提供接入时选定的那一档", () => {
  it("选了哪一档就只给哪一档", () => {
    for (const value of ["kamei14", "semantic", "kamei14+semantic"]) {
      const choices = featureSetChoicesFor(value);
      expect(choices).toHaveLength(1);
      expect(choices[0].value).toBe(value);
    }
  });

  it("选「14 维 + 语义」时不附赠「仅 14 维」——要对比就接入两个仓库", () => {
    const choices = featureSetChoicesFor("kamei14+semantic");
    expect(choices.map((item) => item.value)).toEqual(["kamei14+semantic"]);
  });

  it("老仓库没有该字段时按 kamei14 处理", () => {
    for (const empty of [null, undefined, ""]) {
      expect(featureSetChoicesFor(empty)[0].value).toBe("kamei14");
    }
  });

  it("认不出的值原样返回，不悄悄换成别的档", () => {
    const choices = featureSetChoicesFor("some-future-set");
    expect(choices).toHaveLength(1);
    expect(choices[0].value).toBe("some-future-set");
    // 没有显示名时回退到原值，而不是猜一个
    expect(choices[0].label).toBe("some-future-set");
  });

  it("返回的显示名与他人看到的说法一致", () => {
    expect(featureSetChoicesFor("semantic")[0].label).toBe(FEATURE_SET_LABELS.semantic);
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
