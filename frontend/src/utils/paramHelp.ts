/**
 * 超参数的中文解释，供训练页的问号使用。
 *
 * 为什么单独一份：参数名（`n_estimators`、`learning_rate`）对评审员没有意义，
 * 而「调大它会怎样」才是真正要回答的问题。解释统一写成「它是什么 + 调大调小的影响」，
 * 让人在不离开页面的情况下决定要不要改默认值。
 */
export interface ParamHelp {
  /** 一句话：这个参数控制什么 */
  what: string;
  /** 调大 / 调小的影响 */
  effect: string;
}

export const PARAM_HELP: Record<string, ParamHelp> = {
  n_estimators: {
    what: "森林里种多少棵树（或提升多少轮）",
    effect: "树越多结果越稳、越不容易因为随机性波动，但训练时间线性增长。调到 300 以上通常收益已经很小。",
  },
  max_depth: {
    what: "每棵树最多允许多深",
    effect: "越深越能拟合复杂规律，也越容易「背答案」（过拟合），在新数据上反而变差。默认 6 是比较稳的折中。",
  },
  learning_rate: {
    what: "每棵树对最终结果的贡献比例",
    effect: "调小需要更多轮才能收敛但通常更准；调大收敛快但容易冲过头。常用的做法是调小到 0.05 并同时增加轮数。",
  },
  C: {
    what: "正则强度的倒数",
    effect: "C 越大模型越敢贴合训练数据，越小越保守。样本少或噪声多时调小（如 0.1）更稳。",
  },
  alpha: {
    what: "平滑系数",
    effect: "给每个特征的出现次数加一个底数，避免「没见过」就被判成概率 0。默认 1.0 即可，几乎不需要改。",
  },
  epochs: {
    what: "把训练数据完整过多少遍",
    effect: "太少会欠拟合（loss 还在明显下降），太多会过拟合（训练 loss 降、验证 AUC 掉头向下）。看曲线决定。",
  },
  hidden: {
    what: "网络中间层的宽度",
    effect: "越宽能表达的规律越复杂，但参数变多、更容易过拟合。上千行的样本量下 32~64 足够。",
  },
};

/** 取某个参数的解释；未收录时给出通用兜底，不留空白。 */
export function paramHelp(key: string): ParamHelp {
  return (
    PARAM_HELP[key] ?? {
      what: "该算法的可调参数",
      effect: "保持默认值通常就是稳妥选择；需要对比时再单独调整某一个。",
    }
  );
}
