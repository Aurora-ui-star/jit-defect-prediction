import type { ReactNode } from "react";

export type DataStateKind = "loading" | "empty" | "error" | "blocked" | "info";

interface DataStateProps {
  kind: DataStateKind;
  title?: string;
  message: string;
  details?: ReactNode;
  action?: ReactNode;
  compact?: boolean;
}

const ICONS: Record<DataStateKind, string> = {
  loading: "…",
  empty: "·",
  error: "!",
  blocked: "?",
  info: "i",
};

const DEFAULT_TITLES: Record<DataStateKind, string> = {
  loading: "正在加载",
  empty: "暂无数据",
  error: "加载失败",
  blocked: "暂不可用",
  info: "提示",
};

/**
 * 全站统一的数据状态。
 *
 * 错误、空数据与未就绪是三种不同的业务含义，视觉上必须可区分，不能都渲染成
 * 一块灰字。加载态使用 `status`，错误态使用 `alert`。
 */
export function DataState({
  kind,
  title,
  message,
  details,
  action,
  compact = false,
}: DataStateProps) {
  const className = [
    "ui-state",
    `is-${kind}`,
    compact ? "is-compact" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div
      className={className}
      role={kind === "error" ? "alert" : "status"}
      aria-live={kind === "loading" ? "polite" : undefined}
    >
      <span className="ui-state-icon" aria-hidden="true">
        {ICONS[kind]}
      </span>
      <p className="ui-state-title">{title ?? DEFAULT_TITLES[kind]}</p>
      <p className="ui-state-description">{message}</p>
      {details && <p className="ui-state-details">{details}</p>}
      {action && <div className="ui-state-actions">{action}</div>}
    </div>
  );
}
