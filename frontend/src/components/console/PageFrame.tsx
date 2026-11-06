import type { ReactNode } from "react";

import { PageActions } from "./PageActions";

interface PageFrameProps {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}

/**
 * 工作台页面统一骨架。
 *
 * 标题、说明和主操作在全部业务页使用同一位置与节奏，页面只负责内容区，
 * 避免每个页面重新拼一遍页头。
 */
export function PageFrame({
  eyebrow,
  title,
  description,
  actions,
  children,
  className,
}: PageFrameProps) {
  return (
    <section className={className ? `ui-page ${className}` : "ui-page"}>
      <header className="ui-page-header">
        <div className="ui-page-heading">
          {eyebrow && <span className="ui-page-eyebrow">{eyebrow}</span>}
          <h1 className="ui-page-title">{title}</h1>
          {description && <p className="ui-page-description">{description}</p>}
        </div>
        {actions && <PageActions>{actions}</PageActions>}
      </header>
      <div className="ui-page-body">{children}</div>
    </section>
  );
}
