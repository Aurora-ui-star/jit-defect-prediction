import { Card } from "antd";

import { PageHeading } from "../components/PageHeading";
import { StateHint } from "../components/StateHint";

/**
 * 尚未接入数据的页面占位。
 *
 * 为什么留位而不是隐藏导航：九宫格验收是「逐格点过去」，条目缺席比条目空着更难解释；
 * 留位后各页面的负责人只需填内容，不必再改导航与路由，减少并发冲突。
 * 每个页面交付后，把对应的 wrapper 换成真实实现即可。
 */
interface PendingPageProps {
  eyebrow: string;
  title: string;
  description: string;
  /** 这一页依赖的后端接口，写清楚是为了让下一个人知道该等谁 */
  waitingFor: string;
  /** 本页要覆盖的九宫格条目 */
  gridItem: string;
}

function PendingPage({ eyebrow, title, description, waitingFor, gridItem }: PendingPageProps) {
  return (
    <>
      <PageHeading eyebrow={eyebrow} title={title} description={description} />
      <Card className="panel-card">
        <StateHint kind="empty" message={`${gridItem} · 页面骨架已就位，等待数据接口`} />
        <p className="muted" style={{ marginTop: 12 }}>
          依赖接口：{waitingFor}
        </p>
      </Card>
    </>
  );
}

/** 数据集页（图 1 ②③）：样本展示、统计、清洗与前后对比。 */
export function DatasetPage() {
  return (
    <PendingPage
      eyebrow="数据接入"
      title="数据集"
      description="查看已收集的提交样本、标签分布，并对样本执行清洗。"
      waitingFor="GET /repositories/{id}/samples · /sample-stats · /feature-distribution"
      gridItem="九宫格 ②③"
    />
  );
}

/** 训练页（图 1 ④）：选算法、调超参、调训练集比例、看每轮曲线。 */
export function TrainingPage() {
  return (
    <PendingPage
      eyebrow="模型与评估"
      title="模型训练"
      description="选择特征集与算法、调整超参数与训练集比例，训练过程中查看每轮 loss 与 AUC。"
      waitingFor="POST /repositories/{id}/train · GET /algorithms"
      gridItem="九宫格 ④"
    />
  );
}

/** 评估页（图 1 ⑥）：阈值滑块、指标多选、随阈值重算。 */
export function EvaluationPage() {
  return (
    <PendingPage
      eyebrow="模型与评估"
      title="模型评估"
      description="调整缺陷判定阈值、勾选关注指标，查看指标随阈值的变化。"
      waitingFor="PUT /repositories/{id}/threshold · 模型指标落库"
      gridItem="九宫格 ⑥"
    />
  );
}

/** 模型管理页（图 1 ①④）：模型清单、对比、切换生效、删除。 */
export function ModelManagementPage() {
  return (
    <PendingPage
      eyebrow="模型与评估"
      title="模型管理"
      description="查看全部已训练模型的类型、特征集与指标，对比后切换生效模型。"
      waitingFor="GET /models · PUT /models/{id}/activate · DELETE /models/{id}"
      gridItem="九宫格 ①④"
    />
  );
}

/** 预测页（图 1 ⑤）：选模型 + 选待预测仓库，支持跨仓库预测。 */
export function PredictPage() {
  return (
    <PendingPage
      eyebrow="模型与评估"
      title="预测"
      description="选择一个模型和一个待预测仓库，对仓库内的提交批量打分。"
      waitingFor="POST /predictions/run"
      gridItem="九宫格 ⑤"
    />
  );
}
