import { Alert, Button, Select, Slider, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useMemo, useState } from "react";

import { modelLabel } from "../api/models";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { useSelectedModel } from "../hooks/useSelectedModel";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import {
  DEMO_MODELS,
  DEMO_PREDICTIONS,
  DEMO_REPOSITORIES,
} from "../demo/mockConsoleData";
import type { DemoPrediction } from "../demo/mockConsoleData";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { goTo } from "../state/consoleState";

/** 显式演示模式下的预测工作台：展示模型/数据集选择和概率/标签结果。 */
export function DemoPredictPage() {
  const { selected, select: selectModel } = useSelectedModel(DEMO_MODELS);
  const selectedModel = selected ?? DEMO_MODELS[0];
  const [repositoryId, setRepositoryId] = useState(DEMO_REPOSITORIES[0].id);
  const [threshold, setThreshold] = useState(0.5);
  const [results, setResults] = useState<DemoPrediction[] | null>(null);
  const selectedRepository =
    DEMO_REPOSITORIES.find((repository) => repository.id === repositoryId) ??
    DEMO_REPOSITORIES[0];

  const modelSource = `${modelLabel(selectedModel.model_type)} · ${
    selectedRepository.url.split("/").slice(-2).join("/")
  } 本仓库模型`;

  const columns = useMemo<ColumnsType<DemoPrediction>>(
    () => [
      { title: "提交", dataIndex: "commit_hash", render: (value: string) => <code>{value}</code> },
      { title: "作者", dataIndex: "author" },
      {
        title: "缺陷概率",
        dataIndex: "probability",
        width: 110,
        align: "right",
        className: "num-cell",
        render: (value: number) => `${(value * 100).toFixed(1)}%`,
      },
      {
        title: "预测标签",
        key: "label",
        width: 120,
        align: "center",
        render: (_, row) =>
          row.probability >= threshold ? (
            <Tag color="red">引入缺陷</Tag>
          ) : (
            <Tag color="green">未引入缺陷</Tag>
          ),
      },
      {
        title: "风险等级",
        dataIndex: "risk_level",
        width: 110,
        align: "center",
        render: (value: DemoPrediction["risk_level"]) => <RiskLevelTag level={value} />,
      },
      { title: "模型来源", dataIndex: "model_source" },
    ],
    [threshold],
  );

  return (
    <PageFrame
      eyebrow="模型与评估"
      title="预测"
      description="加载模型并选择待预测仓库，查看预测概率与标签；当前为前端样例数据。"
      actions={<Tag color="gold">演示数据</Tag>}
    >
      <SectionCard title="预测配置" description="调用真实接口前，用样例行验证交互和结果展示">
        <div className="demo-eval-grid">
          <div className="demo-field">
            <span className="ui-field-label">模型</span>
            <Select
              aria-label="预测模型"
              value={selectedModel.id}
              onChange={(value) => {
                selectModel(value);
                setResults(null);
              }}
              options={DEMO_MODELS.map((model) => ({
                value: model.id,
                label: `${modelLabel(model.model_type)} · ${model.feature_set}`,
              }))}
            />
            <span className="ui-field-hint">
              {modelSource} · 与评估、模型管理共用当前选择
            </span>
          </div>
          <div className="demo-field">
            <span className="ui-field-label">待预测仓库</span>
            <Select
              aria-label="待预测仓库"
              value={repositoryId}
              onChange={(value) => {
                setRepositoryId(value);
                setResults(null);
              }}
              options={DEMO_REPOSITORIES.map((repository) => ({
                value: repository.id,
                label: formatRepositoryLabel(repository),
              }))}
            />
          </div>
          <div className="demo-field">
            <span className="ui-field-label">标签阈值</span>
            <strong className="demo-threshold-value">{threshold.toFixed(2)}</strong>
            <Slider
              aria-label="标签阈值"
              ariaLabelForHandle={["标签阈值"]}
              min={0.1}
              max={0.9}
              step={0.05}
              value={threshold}
              onChange={(value) => {
                setThreshold(value);
                setResults(null);
              }}
            />
          </div>
        </div>
        <div className="ui-actions-row" style={{ marginTop: 14 }}>
          <Button type="primary" onClick={() => setResults(DEMO_PREDICTIONS)}>
            运行预测
          </Button>
          {results && <span className="muted">已生成 {results.length} 条演示预测</span>}
        </div>
      </SectionCard>

      <SectionCard title="预测结果" extra={<Tag color="gold">演示数据</Tag>}>
        {!results ? (
          <DataState
            compact
            kind="empty"
            title="等待运行预测"
            message="选择模型、仓库和标签阈值后点击“运行预测”，这里会展示概率、标签和模型来源。"
          />
        ) : (
          <>
          <Alert
            type="info"
            showIcon
            message="演示模式：结果未写入后端；真实模式会显示后端返回的模型来源和预测标签。"
            style={{ marginBottom: 12 }}
          />
          <Table<DemoPrediction>
            rowKey="commit_hash"
            size="small"
            dataSource={results}
            columns={columns}
            pagination={false}
            scroll={{ x: 900 }}
          />
          </>
        )}
      </SectionCard>

      {results && (
        <WorkflowNext
          step="06 · 批量预测"
          title="预测结果已生成，进入人工审查"
          description="演示结果尚未写入后端；真实流程会在预测完成后把高风险提交送入审查队列。"
          actions={
            <>
              <Button
                type="primary"
                onClick={() => goTo({ view: "risks", repo: repositoryId })}
              >
                查看风险提交
              </Button>
              <Button className="soft-button" onClick={() => goTo({ view: "models" })}>
                更换预测模型
              </Button>
            </>
          }
        />
      )}
    </PageFrame>
  );
}
