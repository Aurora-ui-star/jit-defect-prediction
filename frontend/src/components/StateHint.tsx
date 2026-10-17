import type { ReactNode } from "react";

export type HintKind = "loading" | "error" | "empty";

interface StateHintProps {
  kind: HintKind;
  message: string;
  /** 需要用户采取动作时（如「返回第一页」）传入 */
  action?: ReactNode;
}

/** 加载 / 出错 / 无数据三种状态的统一提示，保证各页面观感一致。 */
export function StateHint({ kind, message, action }: StateHintProps) {
  const className = kind === "error" ? "hint hint-error" : "hint";
  return (
    <div className={className} role={kind === "error" ? "alert" : "status"}>
      <p>{message}</p>
      {action}
    </div>
  );
}
