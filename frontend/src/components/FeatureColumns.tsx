import type { ColumnsType } from "antd/es/table";

import { FEATURE_META, MISSING_TEXT, formatFeatureValue, readFeatureValue } from "../utils/features";
import { HelpTip } from "./HelpTip";

/** 一条样本上的特征取值；后端未返回时为 undefined。 */
export type FeatureValues =
  | Record<string, string | number | boolean | null | undefined>
  | null
  | undefined;

/** 表格行只要带 `features` 字段就能用这组列。 */
interface FeatureRow {
  features?: FeatureValues;
}

/**
 * Kamei 14 维特征列。
 *
 * 为什么把 14 列直接摊在表格里，而不是「点开一行再看」：
 * 这份表的主要用途就是**横向扫**——看哪些提交的改动量、熵、经验值异常。
 * 收进展开行后，必须一条条点开才能比较，等于把「浏览」变成了「逐条查阅」。
 * 摊平之后可以一眼看出同一页里谁的行数特别大、谁的熵特别高。
 *
 * 列宽压到 72px：14 列加上左侧 4 列信息列约 1200px，靠横向滚动容纳，
 * 首屏仍能看到前 12 个特征，不需要先滚动才能判断值不值得看。
 */
export function featureColumns<T extends FeatureRow>(): ColumnsType<T> {
  return FEATURE_META.map((meta) => ({
    title: (
      <span className="feature-col-head">
        {meta.short}
        <HelpTip title={`${meta.name}（${meta.short}）`}>
          <p>{meta.desc}</p>
          <p>
            后端字段名 <code>{meta.key}</code>
          </p>
        </HelpTip>
      </span>
    ),
    key: meta.key,
    width: 76,
    align: "right" as const,
    className: "num-cell feature-col",
    render: (_: unknown, row: T) => {
      const value = readFeatureValue(row.features, meta);
      return value === undefined || value === null
        ? MISSING_TEXT
        : formatFeatureValue(value, meta.kind);
    },
  }));
}

/** 表格横向滚动宽度：信息列宽 + 14 个特征列。 */
export const FEATURE_SCROLL_WIDTH = 1280;
