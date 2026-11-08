import type { ReactNode } from "react";

interface SectionCardProps {
  title?: ReactNode;
  description?: string;
  extra?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  flush?: boolean;
}

/** 统一的内容区块，替代各页面直接拼装 Card 与自造标题栏。 */
export function SectionCard({
  title,
  description,
  extra,
  children,
  className,
  bodyClassName,
  flush = false,
}: SectionCardProps) {
  return (
    <section className={className ? `ui-section-card ${className}` : "ui-section-card"}>
      {(title || description || extra) && (
        <div className="ui-section-head">
          <div className="ui-section-head-main">
            {title && <h2 className="ui-section-title">{title}</h2>}
            {description && <p className="ui-section-description">{description}</p>}
          </div>
          {extra && <div className="ui-section-extra">{extra}</div>}
        </div>
      )}
      <div
        className={[
          "ui-section-body",
          flush ? "is-flush" : "",
          bodyClassName ?? "",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        {children}
      </div>
    </section>
  );
}
