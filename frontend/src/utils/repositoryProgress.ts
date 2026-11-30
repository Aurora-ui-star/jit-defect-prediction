import type { Repository } from "../api/types";

/**
 * 单个仓库的全流程进度。
 *
 * 原来这根进度条挂在侧栏底部，是全站口径：不管你在看哪个仓库，都显示同一个百分比。
 * 问题是用户面对的永远是某一个仓库，「全站 100%」既不能反映手上这个仓库走到哪一步，
 * 也会让人误以为所有仓库都完成了。因此改成按仓库计算，放进分析状态列。
 *
 * 七个里程碑的判定全部来自 `GET /repositories` 与 `GET /models` 的既有字段，
 * 不新增接口：
 * - 接入仓库：这一行存在即为完成
 * - 解析完成：`status === DONE`
 * - 样本就绪：`commits > 0`
 * - 训练出模型：该仓库有模型记录
 * - 指标可评估：其中至少一个模型算出了 AUC
 * - 模型可用：其中至少一个模型算出了指标（不再要求手动指定默认模型）
 * - 完成预测：`high_risk_commits > 0`
 */
export interface RepoMilestone {
  key: string;
  label: string;
  /** 达成条件说明，弹层里逐条列出 */
  hint: string;
  weight: number;
  done: boolean;
}

/** 各里程碑在总进度中的权重，合计 100。 */
export const REPO_MILESTONE_WEIGHTS = {
  repository: 10,
  analyzed: 20,
  samples: 15,
  training: 20,
  metrics: 10,
  active: 10,
  predicted: 15,
} as const;

/** 汇总某个仓库的模型情况，由列表页一次性拉取后传入，避免每行各查一次。 */
export interface RepoModelSummary {
  /** 该仓库的模型数量 */
  count: number;
  /** 是否至少有一个模型算出 AUC */
  hasMetrics: boolean;
}

export const EMPTY_MODEL_SUMMARY: RepoModelSummary = {
  count: 0,
  hasMetrics: false,
};

/**
 * 算出某仓库的七个里程碑与总进度。
 *
 * 解析中或失败时，后面的步骤不可能完成，因此不额外判断：`commits`、
 * `high_risk_commits` 本身就是 0，判定自然为未达成。
 */
export function repoMilestones(
  repo: Repository,
  models: RepoModelSummary = EMPTY_MODEL_SUMMARY,
): RepoMilestone[] {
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
    {
      key: "training",
      label: "训练出模型",
      hint: "在模型训练页跑完至少一次训练，这个仓库有了自己的模型。",
      weight: REPO_MILESTONE_WEIGHTS.training,
      done: models.count > 0,
    },
    {
      key: "metrics",
      label: "指标可评估",
      hint: "模型算出了 AUC 等指标，可以横向比较算法优劣。",
      weight: REPO_MILESTONE_WEIGHTS.metrics,
      done: models.hasMetrics,
    },
    {
      key: "active",
      label: "模型可用",
      hint: "模型指标已算出，可以在预测页选它跑预测。",
      weight: REPO_MILESTONE_WEIGHTS.active,
      done: models.hasMetrics,
    },
    {
      key: "predicted",
      label: "完成预测",
      hint: "跑过一次预测，风险提交列表里有可审查的提交。",
      weight: REPO_MILESTONE_WEIGHTS.predicted,
      done: repo.high_risk_commits > 0,
    },
  ];
}

/** 总进度 0~100，等于已达成里程碑的权重之和。 */
export function repoProgressPercent(milestones: RepoMilestone[]): number {
  return milestones.reduce((sum, item) => sum + (item.done ? item.weight : 0), 0);
}
