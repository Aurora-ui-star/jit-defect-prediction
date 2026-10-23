import type { ReactNode } from "react";

interface PageHeadingProps {
  /** 标题上方的小标签，用于标识页面所属模块 */
  eyebrow?: string;
  title: string;
  description?: string;
  /** 右侧元信息，如当前模型、时间范围等 */
  extra?: ReactNode;
}

/**
 * 页面标题区：标题 + 副标题，右侧可放元信息。
 *
 * 单独成文件而非放在 AppLayout 里，是为了让 AppLayout 只导出组件，
 * 避免 react-refresh 的「混合导出」警告。
 */
export function PageHeading({ eyebrow, title, description, extra }: PageHeadingProps) {
  return (
    <div className="page-heading">
      <div className="page-heading-main">
        {eyebrow && <span className="page-eyebrow">{eyebrow}</span>}
        <h1 className="page-heading-title">{title}</h1>
        {description && <p className="page-heading-desc">{description}</p>}
      </div>
      {extra && <div className="page-heading-extra">{extra}</div>}
    </div>
  );
}
