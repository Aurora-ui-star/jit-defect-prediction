import { Alert, Button, Checkbox, Select, Slider, Tag } from "antd";
import { useMemo, useState } from "react";

import { modelLabel } from "../api/models";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import {
  DEMO_EVALUATION_BASE,
  DEMO_MODELS,
  demoEvaluationAt,
} from "../demo/mockConsoleData";
import { useSelectedModel } from "../hooks/useSelectedModel";
import { goTo } from "../state/consoleState";

const METRICS = [
  { value: "auc", label: "AUC" },
  { value: "f1", label: "F1" },
  { value: "precision", label: "Precision" },
  { value: "recall", label: "Recall" },
  { value: "mcc", label: "MCC" },
  { value: "recall_at_20pct_loc", label: "Recall@20%LOC" },
  { value: "popt", label: "Popt" },
] as const;

type MetricKey = (typeof METRICS)[number]["value"];

function fmt(value: number): string {
  return value.toFixed(3);
}

const CHART_WIDTH = 760;
const CHART_HEIGHT = 220;
const CHART_PAD = { top: 20, right: 22, bottom: 30, left: 44 };
const CHART_THRESHOLDS = Array.from({ length: 17 }, (_, index) =>
  Number((0.1 + index * 0.05).toFixed(2)),
);

function EvalSensitivityChart({
  threshold,
  quality,
}: {
  threshold: number;
  quality: number;
}) {
  const plotWidth = CHART_WIDTH - CHART_PAD.left - CHART_PAD.right;
  const plotHeight = CHART_HEIGHT - CHART_PAD.top - CHART_PAD.bottom;
  const xOf = (value: number) =>
    CHART_PAD.left + ((value - 0.1) / 0.8) * plotWidth;
  const yOf = (value: number) =>
    CHART_PAD.top + (1 - Math.max(0, Math.min(1, value))) * plotHeight;
  const points = CHART_THRESHOLDS.map((value) => ({
    threshold: value,
    ...(() => {
      const point = demoEvaluationAt(value);
      return {
        ...point,
        f1: Math.min(1, point.f1 * quality),
        precision: Math.min(1, point.precision * quality),
        recall: Math.min(1, point.recall * quality),
      };
    })(),
  }));
  const lineOf = (key: "f1" | "precision" | "recall") =>
    points
      .map((point) => `${xOf(point.threshold)},${yOf(point[key])}`)
      .join(" ");

  return (
    <>
      <svg
        className="demo-eval-chart"
        viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
        role="img"
        aria-label="F1、Precision、Recall 随阈值变化曲线"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((value) => (
          <g key={value}>
            <line
              className="demo-chart-grid"
              x1={CHART_PAD.left}
              x2={CHART_WIDTH - CHART_PAD.right}
              y1={yOf(value)}
              y2={yOf(value)}
            />
            <text
              className="demo-chart-axis"
              x={CHART_PAD.left - 8}
              y={yOf(value) + 3}
              textAnchor="end"
            >
              {Math.round(value * 100)}%
            </text>
          </g>
        ))}
        {[0.1, 0.3, 0.5, 0.7, 0.9].map((value) => (
          <text
            className="demo-chart-axis"
            key={value}
            x={xOf(value)}
            y={CHART_HEIGHT - 8}
            textAnchor="middle"
          >
            {value.toFixed(1)}
          </text>
        ))}
        <line
          className="demo-chart-threshold"
          x1={xOf(threshold)}
          x2={xOf(threshold)}
          y1={CHART_PAD.top}
          y2={CHART_PAD.top + plotHeight}
        />
        <polyline className="demo-chart-line is-f1" points={lineOf("f1")} />
        <polyline
          className="demo-chart-line is-precision"
          points={lineOf("precision")}
        />
        <polyline
          className="demo-chart-line is-recall"
          points={lineOf("recall")}
        />
      </svg>
      <div className="demo-chart-legend">
        <span><i className="is-f1" />F1</span>
        <span><i className="is-precision" />Precision</span>
        <span><i className="is-recall" />Recall</span>
        <span>虚线：当前阈值 {threshold.toFixed(2)}</span>
      </div>
    </>
  );
}

/** 显式演示模式下的评估工作台：所有数值来自前端样例数据。 */
export function DemoEvaluationPage() {
  const { selected: selectedModelOption, select: selectModel } =
    useSelectedModel(DEMO_MODELS);
  const selectedModel = selectedModelOption ?? DEMO_MODELS[0];
  const [threshold, setThreshold] = useState(0.5);
  const [selected, setSelected] = useState<MetricKey[]>([
    "auc",
    "f1",
    "precision",
    "recall",
    "mcc",
  ]);
  const result = useMemo(() => demoEvaluationAt(threshold), [threshold]);
  const quality =
    (selectedModel.auc ?? DEMO_EVALUATION_BASE.auc) / DEMO_EVALUATION_BASE.auc;
  const values: Record<MetricKey, number> = {
    auc: selectedModel.auc ?? DEMO_EVALUATION_BASE.auc,
    f1: Math.min(1, result.f1 * quality),
    precision: Math.min(1, result.precision * quality),
    recall: Math.min(1, (selectedModel.recall ?? result.recall) * quality),
    mcc: selectedModel.mcc ?? result.mcc,
    recall_at_20pct_loc:
      selectedModel.recall_at_20pct_loc ?? DEMO_EVALUATION_BASE.recall_at_20pct_loc,
    popt: selectedModel.popt ?? DEMO_EVALUATION_BASE.popt,
  };

  return (
    <PageFrame
      eyebrow="模型与评估"
      title="模型评估"
      description="调整缺陷阈值并选择指标，观察指标随阈值的变化；当前为前端样例数据。"
      actions={<Tag color="gold">演示数据</Tag>}
    >
      <SectionCard
        title="评估条件"
        description={`演示模型：${modelLabel(selectedModel.model_type)}`}
      >
        <div className="demo-eval-grid">
          <label className="demo-field" htmlFor="demo-eval-model">
            <span className="ui-field-label">评估模型</span>
            <Select
              id="demo-eval-model"
              aria-label="评估模型"
              value={selectedModel.id}
              onChange={selectModel}
              options={DEMO_MODELS.map((model) => ({
                value: model.id,
                label: `${modelLabel(model.model_type)} · ${model.feature_set}`,
              }))}
            />
            <span className="ui-field-hint">
              {selectedModel.name} · 与预测、模型管理共用当前选择
            </span>
          </label>
          <label className="demo-field" htmlFor="demo-eval-threshold">
            <span className="ui-field-label">缺陷阈值</span>
            <strong className="demo-threshold-value">{threshold.toFixed(2)}</strong>
            <Slider
              id="demo-eval-threshold"
              ariaLabelForHandle={["缺陷阈值"]}
              min={0.1}
              max={0.9}
              step={0.05}
              value={threshold}
              onChange={setThreshold}
              tooltip={{ formatter: (value) => Number(value).toFixed(2) }}
            />
          </label>
          <div className="demo-field">
            <span className="ui-field-label">展示指标</span>
            <Checkbox.Group
              value={selected}
              onChange={(values) => setSelected(values as MetricKey[])}
              options={METRICS.map((metric) => ({
                value: metric.value,
                label: metric.label,
              }))}
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="指标结果"
        description={`阈值 ${threshold.toFixed(2)} · 样本 ${DEMO_EVALUATION_BASE.samples} 条`}
      >
        {selected.length === 0 ? (
          <Alert type="info" showIcon message="请至少选择一个指标" />
        ) : (
          <div className="ui-kpi-grid">
            {METRICS.filter((metric) => selected.includes(metric.value)).map((metric) => (
              <div className="ui-kpi" key={metric.value}>
                <span className="ui-kpi-label">{metric.label}</span>
                <strong className="ui-kpi-value">{fmt(values[metric.value])}</strong>
                <span className="ui-kpi-hint">
                  {metric.value === "f1" ||
                  metric.value === "precision" ||
                  metric.value === "mcc"
                    ? "随阈值实时重算"
                    : "演示模型评估值"}
                </span>
              </div>
            ))}
          </div>
        )}
        <div className="demo-eval-chart-wrap">
          <EvalSensitivityChart threshold={threshold} quality={quality} />
        </div>
        <div className="demo-confusion" aria-label="混淆矩阵计数">
          <span>TP {result.tp}</span>
          <span>TN {result.tn}</span>
          <span>FP {result.fp}</span>
          <span>FN {result.fn}</span>
        </div>
      </SectionCard>

      <WorkflowNext
        step="04 · 模型评估"
        title="阈值确认后，让模型进入审查链路"
        description="演示模式不会写回后端；真实模式需要先把模型设为默认，风险列表才会使用这套阈值与预测结果。"
        actions={
          <>
            <Button type="primary" onClick={() => goTo({ view: "models" })}>
              去模型管理
            </Button>
            <Button className="soft-button" onClick={() => goTo({ view: "risks" })}>
              查看风险提交
            </Button>
          </>
        }
      />
    </PageFrame>
  );
}
