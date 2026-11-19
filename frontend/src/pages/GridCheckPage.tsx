import { Card, Tag } from "antd";
import { useState } from "react";

import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { goTo } from "../state/consoleState";
import type { ConsoleView } from "../state/consoleState";

/**
 * 九宫格功能自检页。
 *
 * 为什么需要这一页：系统是按「业务功能」分页的（仓库 / 风险 / 数据集 / 训练…），
 * 而《项目要求》附图是按「九格能力」验收的。两者顺序不同，评委照图逐格点过去时
 * 会在导航里找不到「数据库存储」「预测性能评估」这类字眼，容易判定某格没做。
 *
 * 这里不改页面结构（⑦⑧ 拆成独立页会丢掉「这是哪条提交」的上下文、③ 拆出去要重选仓库），
 * 而是补一张**索引**：每格显示状态，并给一个「去看」按钮跳到真实内容所在的位置。
 */

type GridStatus = "done" | "partial" | "blocked" | "out";

interface GridCell {
  no: number;
  title: string;
  /** 图上写的要求，逐条列出来便于对照 */
  items: string[];
  /** 图上那句「注」 */
  note?: string;
  status: GridStatus;
  /** 状态说明：现在到底能做什么、缺什么 */
  detail: string;
  /** 去哪看；不给就是本系统里还没有对应界面 */
  target?: { view: ConsoleView; label: string };
}

const STATUS_META: Record<GridStatus, { label: string; color: string }> = {
  done: { label: "可用", color: "green" },
  partial: { label: "部分完成", color: "gold" },
  blocked: { label: "等后端接口", color: "orange" },
  out: { label: "不在本期范围", color: "default" },
};

const CELLS: GridCell[] = [
  {
    no: 1,
    title: "数据库存储",
    items: ["缺陷数据集", "用户信息", "用户配置信息", "已训练模型", "算法库"],
    note: "异常关闭重开后自动填充用户已做的设置",
    status: "done",
    detail:
      "用户、设置、缺陷数据集与已训练模型均已落库；主题、侧栏与最近仓库可恢复，仓库和筛选状态在 URL 中。算法清单由 GET /algorithms 提供。",
    target: { view: "models", label: "查看已训练模型" },
  },
  {
    no: 2,
    title: "缺陷数据收集",
    items: ["指定仓库", "展示收集好的数据集", "保存到数据库"],
    note: "也可导出 CSV 或 Excel",
    status: "done",
    detail:
      "可在仓库管理接入仓库并展示解析进度；数据集页支持公开数据集导入、CSV 上传、样本浏览、14 维特征、分页与 CSV 导出。",
    target: { view: "datasets", label: "查看数据集" },
  },
  {
    no: 3,
    title: "数据清洗与预处理",
    items: ["常用清洗操作", "预处理操作"],
    note: "图表显示每步前后数据集或指定特征的变化",
    status: "done",
    detail:
      "支持去重、缺失与冲突标注三项可选清洗；只执行勾选步骤，展示清洗前后计数，并按同一组桶边界对比特征分布。",
    target: { view: "datasets", label: "查看清洗区" },
  },
  {
    no: 4,
    title: "模型训练",
    items: ["划分训练集测试集", "选择一个或多个算法", "设置超参数"],
    note: "对比模型性能时可选多个算法",
    status: "done",
    detail:
      "训练页已接通 `POST /repositories/{id}/train` 与 `GET /training-batches/{id}`；可选算法、逐模型超参、训练集比例，完成后展示逐轮曲线与指标，并自动评定本批最优模型。",
    target: { view: "training", label: "去训练页" },
  },
  {
    no: 5,
    title: "模型预测",
    items: ["加载模型", "选择待预测数据集", "展示预测概率与标签"],
    note: "未训练则加载库中现成模型，训练过则自动加载自己的模型",
    status: "done",
    detail:
      "预测页支持选择模型与待预测仓库，调用 `POST /predictions/run` 出概率与标签；未训练过的仓库回退全局模型，预测完成后可跳转风险列表查看。",
    target: { view: "risks", label: "查看预测结果" },
  },
  {
    no: 6,
    title: "预测性能评估",
    items: ["设置缺陷阈值", "选择性能指标"],
    note: "选定指标后展示具体数值",
    status: "partial",
    detail:
      "评估页可按仓库设置风险阈值（`PUT /repositories/{id}/threshold`），展示模型 AUC / F1 / Precision / MCC / Popt / Recall@20%LOC；指标勾选后端暂未提供。",
    target: { view: "evaluation", label: "查看评估页" },
  },
  {
    no: 7,
    title: "预测结果解释",
    items: ["选择不同 XAI 技术", "展示解释结果"],
    status: "partial",
    detail:
      "提交详情已展示贡献度图表与自然语言风险因素；目前仍只有一种解释方式，缺 XAI 方法切换，归因为空时如实提示重新分析。",
    target: { view: "risks", label: "先选一条提交" },
  },
  {
    no: 8,
    title: "缺陷定位及修复",
    items: ["展示源码", "标出可疑代码行", "给出修复建议"],
    status: "partial",
    detail:
      "提交详情已接入定位表格、源码 diff、行号与可疑行分级高亮，并展示修复建议及依据因素；修复建议仍以规则模板为主。",
    target: { view: "risks", label: "先选一条提交" },
  },
  {
    no: 9,
    title: "多种形态",
    items: ["独立 IDE", "插件融入 VS Code 与 Eclipse", "并入 CI/CD"],
    note: "提交后立马触发预测解释与定位修复",
    status: "out",
    detail:
      "属「工程化」交付，不在可视化前端范围内。项目已有 CI 流水线，可作为「并入 CI/CD」的对应物。",
  },
];

/** 图例：把状态含义说透，避免评委猜。 */
function Legend() {
  return (
    <div className="grid-legend">
      {(Object.keys(STATUS_META) as GridStatus[]).map((key) => (
        <span className="grid-legend-item" key={key}>
          <i className={`grid-dot is-${key}`} aria-hidden="true" />
          {STATUS_META[key].label}
        </span>
      ))}
    </div>
  );
}

/**
 * 一格的卡片。
 *
 * 用 `role="button"` + 键盘事件而不是整块包 <button>：卡片里有 Tag 与文字，
 * 换成 button 会丢内边距与白底（这条之前踩过）。
 */
function GridCard({ cell }: { cell: GridCell }) {
  const meta = STATUS_META[cell.status];
  return (
    <Card
      className={`grid-card is-${cell.status}`}
      title={
        <span className="grid-card-title">
          <span className="grid-no">{cell.no}</span>
          {cell.title}
          <Tag color={meta.color}>{meta.label}</Tag>
        </span>
      }
    >
      <ul className="grid-items">
        {cell.items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      {cell.note && <p className="grid-note">注：{cell.note}</p>}
      <p className="grid-detail">{cell.detail}</p>
      {cell.target && (
        <button
          type="button"
          className="grid-go"
          onClick={() => goTo({ view: cell.target!.view })}
        >
          {cell.target.label} →
        </button>
      )}
    </Card>
  );
}

export function GridCheckPage() {
  const [filter, setFilter] = useState<GridStatus | "all">("all");
  const shown =
    filter === "all" ? CELLS : CELLS.filter((cell) => cell.status === filter);
  const counts = (status: GridStatus) =>
    CELLS.filter((cell) => cell.status === status).length;

  return (
    <PageFrame
      eyebrow="验收对照"
      title="九宫格功能自检"
      description="按《项目要求》附图的九格能力逐条对照当前实现。每格给出状态与去看的入口，避免按图验收时找不到对应界面。"
      actions={<Legend />}
    >
      <SectionCard>
        <div className="grid-summary">
          <p className="grid-summary-line">
            共 9 格：
            <strong>{counts("done")}</strong> 格可用、
            <strong>{counts("partial")}</strong> 格部分完成、
            <strong>{counts("blocked")}</strong> 格等后端接口、
            <strong>{counts("out")}</strong> 格不在本期范围。
          </p>
          <div className="grid-filters">
            {(["all", "done", "partial", "blocked", "out"] as const).map(
              (key) => (
                <button
                  key={key}
                  type="button"
                  className={
                    filter === key ? "grid-filter is-active" : "grid-filter"
                  }
                  onClick={() => setFilter(key)}
                >
                  {key === "all"
                    ? `全部 ${CELLS.length}`
                    : `${STATUS_META[key].label} ${counts(key)}`}
                </button>
              ),
            )}
          </div>
        </div>
        <p className="muted">
          「等后端接口」指前端界面已按契约写完，接口到位即可显示数据；「部分完成」指该格的主要能力可用，仍有子项待补。
        </p>
      </SectionCard>

      <div className="grid-board">
        {shown.map((cell) => (
          <GridCard key={cell.no} cell={cell} />
        ))}
      </div>
    </PageFrame>
  );
}
