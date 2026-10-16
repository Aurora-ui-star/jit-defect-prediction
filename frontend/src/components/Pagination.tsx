import { totalPages } from "../utils/format";

interface PaginationProps {
  page: number;
  size: number;
  total: number;
  disabled?: boolean;
  onChange: (page: number) => void;
}

/**
 * 分页控件。
 *
 * 只有一页且停在第一页时不渲染；但若页码已越界（page 大于总页数）仍渲染，
 * 否则用户会卡在空列表上无法返回——对应规格中的「分页边界」场景。
 */
export function Pagination({ page, size, total, disabled = false, onChange }: PaginationProps) {
  const pages = totalPages(total, size);
  if (pages <= 1 && page <= 1) return null;

  return (
    <nav className="pager" aria-label="分页">
      <button type="button" onClick={() => onChange(page - 1)} disabled={disabled || page <= 1}>
        上一页
      </button>
      <span className="pager-info">
        第 {page} / {pages} 页 · 共 {total} 条
      </span>
      <button
        type="button"
        onClick={() => onChange(page + 1)}
        disabled={disabled || page >= pages}
      >
        下一页
      </button>
    </nav>
  );
}
