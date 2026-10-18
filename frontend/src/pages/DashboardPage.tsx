import { Card, Empty } from "antd";

import { PageHeading } from "../components/PageHeading";

/**
 * 趋势看板（Figma 画框 4）—— 分步实施第 4 步实现。
 *
 * 依赖 `API-05 查询缺陷引入趋势`，该接口尚未实现（后端 router 中仅有占位注释），
 * 因此本页先占位，第 4 步会连同后端聚合接口一起做。
 */
export function DashboardPage() {
  return (
    <>
      <PageHeading
        title="缺陷引入趋势"
        description="按时间观察缺陷引入比例与提交量变化"
      />
      <Card>
        <Empty
          description={
            <span className="muted">
              该页面依赖 API-05（缺陷引入趋势），后端接口尚未实现，将在第 4 步一并补上。
            </span>
          }
        />
      </Card>
    </>
  );
}
