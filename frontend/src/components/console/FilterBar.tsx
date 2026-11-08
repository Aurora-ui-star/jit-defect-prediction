import type { ReactNode } from "react";

interface FilterBarProps {
  children: ReactNode;
  label?: string;
  className?: string;
  stacked?: boolean;
}

export function FilterBar({
  children,
  label = "筛选条件",
  className,
  stacked = false,
}: FilterBarProps) {
  return (
    <div
      className={[
        "ui-filter-bar",
        stacked ? "is-stacked" : "",
        className ?? "",
      ]
        .filter(Boolean)
        .join(" ")}
      role="group"
      aria-label={label}
    >
      {children}
    </div>
  );
}
