import { Pagination as AntPagination, Select } from "antd";

import { totalPages } from "../utils/format";

interface TablePaginationProps {
  page: number;
  /** 每页条数 */
  size: number;
  /** 当前筛选条件下的总条数 */
  total: number;
  disabled?: boolean;
  onChangePage: (page: number) => void;
  onChangeSize: (size: number) => void;
}

/** 可选的每页条数，与 Figma 一致。 */
export const PAGE_SIZE_OPTIONS = [10, 20, 50] as const;

/**
 * 表格底部分页条（Figma 画框 2 底部）。
 *
 * 左侧是「共 N 条，当前显示 x–y 条」的说明，右侧是页码与每页条数选择。
 * 只有一页时仍然显示说明——用户要知道总共有多少条，两个按钮变灰即可。
 */
export function TablePagination({
  page,
  size,
  total,
  disabled = false,
  onChangePage,
  onChangeSize,
}: TablePaginationProps) {
  const pages = totalPages(total, size);
  const from = total === 0 ? 0 : (page - 1) * size + 1;
  const to = total === 0 ? 0 : Math.min(page * size, total);

  return (
    <div className="table-pagination">
      <span className="table-pagination-summary">
        共 {total} 条，当前显示 {from}–{to} 条
      </span>

      <div className="table-pagination-controls">
        <Select
          value={size}
          disabled={disabled}
          style={{ width: 112 }}
          onChange={(value) => onChangeSize(value)}
          options={PAGE_SIZE_OPTIONS.map((value) => ({
            value,
            label: `${value} / 页`,
          }))}
        />
        <AntPagination
          current={page}
          pageSize={size}
          total={total}
          showSizeChanger={false}
          showQuickJumper
          disabled={disabled}
          onChange={(next) => onChangePage(next)}
          // 页数很少时也保留页码按钮，便于直接跳转
          showLessItems={pages > 7}
        />
      </div>
    </div>
  );
}
