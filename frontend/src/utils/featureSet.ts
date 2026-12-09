/**
 * 特征集的三种口径与统一命名。
 *
 * 为什么要单独抽一份：需求把特征集从「两种」扩到「三种」——
 * 只用 Kamei 14 维、只用代码语义、两者都用。这三种在训练页、评估页、
 * 数据集页、模型表格里反复出现，命名一旦各写各的，用户会以为它们是不同的东西
 * （之前就同时出现过「仅 Kamei 14 维」「14 维 + 代码语义」「专家 + 语义」三种说法）。
 *
 * 后端当前只产出 `kamei14` 与 `kamei14+semantic` 两种特征集；
 * `semantic`（仅代码语义）已在界面上开放选择，由后端补齐训练管线后生效。
 */

/** 界面可选择的三种特征集。 */
export type FeatureSetChoice = "kamei14" | "semantic" | "kamei14+semantic";

/** 统一的显示名。所有页面、表格、图表都必须走这里。 */
export const FEATURE_SET_LABELS: Record<string, string> = {
  kamei14: "Kamei 14 维",
  semantic: "代码语义",
  "kamei14+semantic": "Kamei 14 维 + 代码语义",
};

/** 显示名；未收录的原样返回，不猜。 */
export function featureSetLabel(value: string | null | undefined): string {
  if (!value) return "—";
  return FEATURE_SET_LABELS[value] ?? value;
}

/** 训练页可选的三种特征集。 */
export const FEATURE_SET_CHOICES: { value: FeatureSetChoice; label: string }[] = [
  { value: "kamei14", label: FEATURE_SET_LABELS.kamei14 },
  { value: "semantic", label: FEATURE_SET_LABELS.semantic },
  { value: "kamei14+semantic", label: FEATURE_SET_LABELS["kamei14+semantic"] },
];

/** 只筛「已有数据」的场景（数据集、评估筛选）用的两项。 */
export const FEATURE_SET_FILTER_OPTIONS: { value: string; label: string }[] = [
  { value: "kamei14", label: FEATURE_SET_LABELS.kamei14 },
  { value: "kamei14+semantic", label: FEATURE_SET_LABELS["kamei14+semantic"] },
];

/** 三种特征集各自的含义，供问号解释复用。 */
export const FEATURE_SET_DESCRIPTIONS: Record<FeatureSetChoice, string> = {
  kamei14:
    "只用人能读懂的 14 个变更度量（改动文件数、变更熵、作者经验等）。训练快、可解释性最好，是所有对比的基线。",
  semantic:
    "只用代码语义向量（把改动内容编码成向量）。能捕捉「改的是什么逻辑」，但单靠它缺少规模类信息，通常不会是最优。",
  "kamei14+semantic":
    "两者都用。语义特征补充「改了什么」，14 维度量补充「改了多少、谁改的」，一般效果最好但训练最慢。",
};

/**
 * 某个仓库可用的特征集（接入时勾选的那几档）。
 *
 * 返回顺序按 FEATURE_SET_CHOICES 的固定顺序，不按用户勾选顺序：
 * 下拉里的次序每次都一样，用户才不会觉得「选项在自己跑」。
 *
 * 兜底规则：
 * - 没有该字段（老仓库）或空数组 → kamei14。这是后端回填的默认值，
 *   也是原先唯一能直接训练的一档，空着会让训练页一个选项都没有。
 * - 认不出的值原样保留，不悄悄换成别的档——那会让用户以为选的是另一套。
 */
export function featureSetChoicesFor(
  repositoryFeatureSets: readonly string[] | null | undefined,
): { value: FeatureSetChoice; label: string }[] {
  const values = (repositoryFeatureSets ?? []).filter((item) => item && item.trim());
  if (values.length === 0) {
    return [FEATURE_SET_CHOICES[0]];
  }
  const known = FEATURE_SET_CHOICES.filter((choice) => values.includes(choice.value));
  const unknown = values.filter(
    (value) => !FEATURE_SET_CHOICES.some((choice) => choice.value === value),
  );
  // 未收录的原样给一项，标签回退到原值，而不是猜一个
  return [
    ...known,
    ...unknown.map((value) => ({ value: value as FeatureSetChoice, label: FEATURE_SET_LABELS[value] ?? value })),
  ];
}
