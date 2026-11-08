import type { ReactNode } from "react";

interface WorkflowNextProps {
  /** 当前阶段的短标签，例如「02 · 数据准备」 */
  step: string;
  title: string;
  description: string;
  actions: ReactNode;
}

/**
 * 阶段页底部的下一步入口。
 *
 * JIT 工具的真实使用是一条连续链路：样本准备好后去训练，模型生效后去审查，
 * 审查后再回看趋势。把「下一步」固定在页面底部，避免用户只能靠侧栏猜流程。
 */
export function WorkflowNext({ step, title, description, actions }: WorkflowNextProps) {
  return (
    <section className="workflow-next" aria-label={`下一步：${title}`}>
      <div className="workflow-next-copy">
        <span className="workflow-next-step">{step}</span>
        <strong>{title}</strong>
        <p>{description}</p>
      </div>
      <div className="workflow-next-actions">{actions}</div>
    </section>
  );
}
