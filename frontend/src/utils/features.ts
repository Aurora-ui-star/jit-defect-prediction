/**
 * Kamei 14 维特征的展示元数据。
 *
 * 顺序与短名以 `backend/app/models/feature_vector.py` 的 `FEATURE_NAMES` /
 * `FEATURE_LABELS` 为准，并与《产品设计文档》「Kamei 14 维度量元」表一致。
 * 后端调整特征时此处需同步，`features.test.ts` 会校验条目数与顺序。
 */

/** 取值形态，决定渲染时的格式化方式。 */
export type FeatureKind = "count" | "float" | "days" | "bool";

export interface FeatureMeta {
  /** 后端字段名 */
  key: string;
  /** 短名，如 NS */
  short: string;
  /** 中文名称 */
  name: string;
  /** 一句话解释该特征衡量什么，供详情页「含义」列使用 */
  desc: string;
  kind: FeatureKind;
}

/** 无法取得取值时的占位符。 */
export const MISSING_TEXT = "—";

export const FEATURE_META: readonly FeatureMeta[] = [
  { key: "f1_ns", short: "NS", name: "修改子系统数", desc: "本次改动涉及的子系统个数，越大说明跨模块越分散", kind: "count" },
  { key: "f2_nd", short: "ND", name: "修改目录数", desc: "本次改动涉及的目录个数", kind: "count" },
  { key: "f3_nf", short: "NF", name: "修改文件数", desc: "本次改动涉及的文件个数，改动面越大风险通常越高", kind: "count" },
  { key: "f4_entropy", short: "Entropy", name: "变更熵", desc: "改动在各文件间的分散程度，熵越高说明越零散", kind: "float" },
  { key: "f5_la", short: "LA", name: "新增代码行数", desc: "本次新增的代码行数", kind: "count" },
  { key: "f6_ld", short: "LD", name: "删除代码行数", desc: "本次删除的代码行数", kind: "count" },
  { key: "f7_lt", short: "LT", name: "变更前文件行数", desc: "改动前被修改文件的总行数", kind: "count" },
  { key: "f8_fix", short: "FIX", name: "是否为修复提交", desc: "提交说明是否表明这是一次缺陷修复", kind: "bool" },
  { key: "f9_ndev", short: "NDEV", name: "参与开发者数", desc: "近期改动由多少位开发者共同参与", kind: "count" },
  { key: "f10_age", short: "AGE", name: "文件平均年龄（天）", desc: "被修改文件的平均存在时长", kind: "days" },
  { key: "f11_sexp", short: "SEXP", name: "子系统经验", desc: "作者在该子系统历史上的提交次数", kind: "float" },
  { key: "f12_rexp", short: "REXP", name: "近期经验", desc: "作者近期的提交频率", kind: "float" },
  { key: "f13_exp", short: "EXP", name: "总体经验", desc: "作者在本仓库的累计提交次数", kind: "float" },
  { key: "f14_nuc", short: "NUC", name: "修改文件的唯一变更次数", desc: "被修改文件历史上的唯一变更次数", kind: "count" },
];

/**
 * 读取一个特征取值。
 *
 * 仓库样本的 `features` 用后端字段名（`f1_ns`…），公开数据集和上传 CSV 的
 * `features` 用 CSV 的短名（`NS`、`LA`…）；两种来源都要能显示同一列。
 */
export function readFeatureValue(
  features: Record<string, string | number | boolean | null | undefined> | null | undefined,
  meta: FeatureMeta,
): string | number | boolean | null | undefined {
  const direct = features?.[meta.key];
  if (direct !== undefined && direct !== null) return direct;
  const short = features?.[meta.short];
  if (short !== undefined && short !== null) return short;
  if (!features) return undefined;
  const lowerKey = meta.key.toLowerCase();
  const lowerShort = meta.short.toLowerCase();
  for (const [key, value] of Object.entries(features)) {
    const normalized = key.toLowerCase();
    if ((normalized === lowerKey || normalized === lowerShort) && value !== undefined) {
      return value;
    }
  }
  return undefined;
}

/** 去掉定点小数的尾随零：0.770 → 0.77，12.0 → 12。 */
function trimFixed(value: number, digits: number): string {
  const text = value.toFixed(digits);
  return text.includes(".") ? text.replace(/0+$/, "").replace(/\.$/, "") : text;
}

/** 把布尔类取值归一为布尔；无法判定时返回 null。 */
function toBoolean(value: number | string | boolean): boolean | null {
  if (typeof value === "boolean") return value;
  if (typeof value === "number") return value === 1 ? true : value === 0 ? false : null;
  const text = value.trim().toLowerCase();
  if (text === "true" || text === "1") return true;
  if (text === "false" || text === "0") return false;
  return null;
}

/**
 * 按特征形态格式化取值。
 *
 * 缺失值返回占位符；非数字（且非布尔）的异常取值原样回显，避免把信息藏掉。
 */
export function formatFeatureValue(
  value: number | string | boolean | null | undefined,
  kind: FeatureKind,
): string {
  if (value === null || value === undefined || value === "") return MISSING_TEXT;

  if (kind === "bool") {
    const flag = toBoolean(value);
    return flag === null ? MISSING_TEXT : flag ? "是" : "否";
  }

  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return String(value);

  if (kind === "count") return Number.isInteger(num) ? String(num) : trimFixed(num, 2);

  if (kind === "days") return trimFixed(num, 1);

  // float：保留 3 位小数；极小非零值改用范围表达，避免显示成 0
  const text = trimFixed(num, 3);
  return text === "0" && num !== 0 ? "<0.001" : text;
}

/**
 * 按 14 维标准顺序把后端返回的特征映射摊平成可渲染的行。
 *
 * 后端可能只返回部分特征（设计文档的响应示例只列了 3 项），因此以
 * {@link FEATURE_META} 为基准遍历，缺失的填占位符——这样表格始终是 14 行，
 * 不会因后端返回的键数变化而跳行。
 */
export function toFeatureRows(
  features: Record<string, number | string | boolean | null> | null | undefined,
): Array<{ meta: FeatureMeta; text: string }> {
  return FEATURE_META.map((meta) => ({
    meta,
    text: formatFeatureValue(readFeatureValue(features, meta), meta.kind),
  }));
}
