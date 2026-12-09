import type { Repository } from "../api/types";

/**
 * 单个仓库的**分析**进度。
 *
 * 原来这根进度条挂在侧栏底部，是全站口径：不管你在看哪个仓库，都显示同一个百分比。
 * 问题是用户面对的永远是某一个仓库，「全站 100%」既不能反映手上这个仓库走到哪一步，
 * 也会让人误以为所有仓库都完成了。因此改成按仓库计算，放进分析状态列。
 *
 * 只算前三步（接入 → 解析 → 样本）。后四步（训练、指标、模型可用、预测）
 * 是用户在训练页和预测页主动做的事，不属于「分析」：把它们算进来会让
 * 一个解析得好好的仓库永远显示不满，用户会以为分析没做完。
 * 那些步骤在各自的页面上有明确反馈，不需要在这里重复。
 *
 * 三步的判定全部来自 `GET /repositories` 的既有字段，不新增接口：
 * - 接入仓库：这一行存在即为完成
 * - 解析完成：`status === DONE`
 * - 样本就绪：`commits > 0`
 */
export interface RepoMilestone {
  key: string;
  label: string;
  /** 达成条件说明，弹层里逐条列出 */
  hint: string;
  weight: number;
  done: boolean;
}

/**
 * 各里程碑在总进度中的权重，合计 100。
 *
 * 解析占一半：它是最耗时、也最容易卡住的一步，进度条主要该反映它。
 * 接入几乎瞬间完成，给最小权重；样本是解析的产出，给其次。
 */
export const REPO_MILESTONE_WEIGHTS = {
  repository: 20,
  analyzed: 50,
  samples: 30,
} as const;

/**
 * 算出某仓库的三个分析里程碑与总进度。
 *
 * 解析中或失败时，后面的步骤不可能完成，因此不额外判断：
 * `commits` 本身是 0，判定自然为未达成。
 */
export function repoMilestones(repo: Repository): RepoMilestone[] {
  return [
    {
      key: "repository",
      label: "接入仓库",
      hint: "仓库已填进系统，等待开始解析。",
      weight: REPO_MILESTONE_WEIGHTS.repository,
      // 这一行存在于列表里，接入这一步就成立了
      done: true,
    },
    {
      key: "analyzed",
      label: "解析完成",
      hint: "克隆仓库、读取提交与改动行、跑 SZZ 标注都已完成。",
      weight: REPO_MILESTONE_WEIGHTS.analyzed,
      done: repo.status === "DONE",
    },
    {
      key: "samples",
      label: "样本就绪",
      hint: "已经有入库的提交，可以算特征、做训练。",
      weight: REPO_MILESTONE_WEIGHTS.samples,
      done: repo.commits > 0,
    },
  ];
}

/** 总进度 0~100，等于已达成里程碑的权重之和。 */
export function repoProgressPercent(milestones: RepoMilestone[]): number {
  return milestones.reduce((sum, item) => sum + (item.done ? item.weight : 0), 0);
}
