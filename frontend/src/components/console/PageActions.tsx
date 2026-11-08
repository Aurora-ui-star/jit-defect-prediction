import type { ReactNode } from "react";

export function PageActions({ children }: { children: ReactNode }) {
  return <div className="ui-page-actions">{children}</div>;
}
