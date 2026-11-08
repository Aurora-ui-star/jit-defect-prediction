import type { ReactNode } from "react";

import { DataState } from "./console/DataState";

export type HintKind = "loading" | "error" | "empty";

interface StateHintProps {
  kind: HintKind;
  message: string;
  /** 需要用户采取动作时（如「返回第一页」）传入 */
  action?: ReactNode;
}

/** 加载 / 出错 / 无数据三种状态的统一提示，保证各页面观感一致。 */
export function StateHint({ kind, message, action }: StateHintProps) {
  return <DataState kind={kind} message={message} action={action} />;
}
