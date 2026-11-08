import { DataState } from "../components/console/DataState";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { useConsoleState } from "../state/consoleState";
import { DemoEvaluationPage } from "./DemoEvaluationPage";
import { DemoPredictPage } from "./DemoPredictPage";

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
  waitingFor: string[];
  /** 当前仍可执行的操作 */
  available: string[];
  /** 本页要覆盖的九宫格条目 */
  gridItem: string;
}

function PendingPage({
  eyebrow,
  title,
  description,
  waitingFor,
  available,
  gridItem,
}: PendingPageProps) {
  return (
    <PageFrame eyebrow={eyebrow} title={title} description={description}>
      <SectionCard>
        <DataState
          kind="blocked"
          title={`${gridItem} · 当前不可执行`}
          message="本页不会用示例数据代替真实结果。接口与数据条件就绪后，这里会展示可操作的完整流程。"
          details={
            <span>
              缺少接口：{waitingFor.join("、")}
            </span>
          }
        />
      </SectionCard>
      <SectionCard title="现在可以做什么" description="不依赖本页缺失接口的已有能力">
        <ul className="blocked-available-list">
          {available.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </SectionCard>
    </PageFrame>
  );
}

/** 评估页（图 1 ⑥）：阈值滑块、指标多选、随阈值重算。 */
export function EvaluationPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoEvaluationPage />;
  return (
    <PendingPage
      eyebrow="模型与评估"
      title="模型评估"
      description="调整缺陷判定阈值、勾选关注指标，查看指标随阈值的变化。"
      waitingFor={["PUT /repositories/{id}/threshold", "按阈值重算指标接口"]}
      available={[
        "在模型管理页查看已经落库的 AUC、F1、Precision、MCC 与 effort-aware 指标",
        "在训练页查看逐轮 loss / 验证 AUC 曲线",
      ]}
      gridItem="九宫格 ⑥"
    />
  );
}

/** 预测页（图 1 ⑤）：选模型 + 选待预测仓库，支持跨仓库预测。 */
export function PredictPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoPredictPage />;
  return (
    <PendingPage
      eyebrow="模型与评估"
      title="预测"
      description="选择一个模型和一个待预测仓库，对仓库内的提交批量打分。"
      waitingFor={["POST /predictions/run", "模型与仓库特征集匹配校验"]}
      available={[
        "在风险提交列表查看当前生效模型的预测结果",
        "按风险等级筛选、排序、分页并导出 CSV",
      ]}
      gridItem="九宫格 ⑤"
    />
  );
}
