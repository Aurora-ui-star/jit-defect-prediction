import {
  Alert,
  App as AntApp,
  Button,
  Checkbox,
  Empty,
  Modal,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  ALL_METRIC_KEYS,
  deleteModel,
  fetchModels,
  modelLabel,
} from "../api/models";
import type { MetricKey, ModelRun } from "../api/models";
import { activateModel } from "../api/training";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { StateHint } from "../components/StateHint";
import { goTo, useConsoleState } from "../state/consoleState";
import { DEMO_MODELS } from "../demo/mockConsoleData";
import { formatDateTime } from "../utils/format";

/** 指标列定义：键名与 `GET /models` 的字段一致，顺序即展示顺序。 */
const METRIC_COLUMNS: {
  key: MetricKey;
  label: string;
  hint: string;
  width: number;
}[] = [
  { key: "auc", label: "AUC", hint: "整体排序能力", width: 84 },
  { key: "f1", label: "F1", hint: "精确率与召回率的调和平均", width: 72 },
  {
    key: "precision",
    label: "Precision",
    hint: "判为风险的提交中真正有缺陷的比例",
    width: 104,
  },
  { key: "mcc", label: "MCC", hint: "类别不平衡下更稳健的相关系数", width: 82 },
  {
    key: "recall_at_20pct_loc",
    label: "Recall@20%LOC",
    hint: "effort-aware：审查前 20% 代码行时的召回",
    width: 136,
  },
  {
    key: "popt",
    label: "Popt",
    hint: "effort-aware：与最优排序的差距，越接近 1 越好",
    width: 74,
  },
];

/** 指标格式化：null 显示「—」，不当 0 显示。 */
function metric(value: number | null): string {
  return value === null ? "—" : value.toFixed(3);
}

interface ModelManagementPageProps {
  /** 前往训练页的入口；未提供时只显示文字提示 */
  onGoTraining?: () => void;
}

/**
 * 模型管理页（九宫格 ①「已训练模型」+ ④「多算法对比」）。
 *
 * 这一页**不新增任何后端接口**——`GET /models` 一直在，只是前端从没调用过。
 * 契约见 `openspec/changes/add-model-management/design.md`。
 *
 * 删除按钮故意做成「禁用 + 说明」而不是隐藏：九宫格验收会逐格点过去，
 * 完全隐藏会显得这一格缺功能；禁用加说明比隐藏诚实，也避免出现点了没反应的按钮。
 */
export function ModelManagementPage({
  onGoTraining,
}: ModelManagementPageProps) {
  const { message } = AntApp.useApp();
  const { demo } = useConsoleState();
  const [models, setModels] = useState<ModelRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [activating, setActivating] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ModelRun | null>(null);
  // 勾选显示的指标列；默认全选，去勾选后表格与对比区只保留勾选的列。
  const [visibleMetrics, setVisibleMetrics] = useState<MetricKey[]>([
    ...ALL_METRIC_KEYS,
  ]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    if (demo) {
      setModels(DEMO_MODELS);
      setLoading(false);
      return;
    }
    try {
      const data = await fetchModels();
      setModels(data.items);
    } catch (cause) {
      setError(asApiError(cause).message);
      setModels([]);
    } finally {
      setLoading(false);
    }
  }, [demo]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleActivate = async (modelRunId: number) => {
    if (demo) {
      setModels((current) =>
        current.map((model) => ({
          ...model,
          is_active: model.id === modelRunId,
        })),
      );
      message.success("演示模式：仅在前端切换生效模型");
      return;
    }
    setActivating(modelRunId);
    setError(null);
    try {
      await activateModel(modelRunId);
      message.success("生效模型已切换");
      // 生效标记是全局唯一的，重新拉清单比本地打补丁更可靠
      await load();
    } catch (cause) {
      // 失败时不动界面上的生效标记：先改界面再失败会让人以为切成功了
      setError(asApiError(cause).message);
    } finally {
      setActivating(null);
    }
  };

  const handleDelete = (model: ModelRun) => {
    if (model.is_active) {
      message.warning("当前生效模型不能直接删除，请先把其他模型设为生效");
      return;
    }
    setPendingDelete(model);
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    if (demo) {
      setModels((current) =>
        current.filter((model) => model.id !== pendingDelete.id),
      );
      setPendingDelete(null);
      message.success("演示模式：模型已从前端样例清单移除");
      return;
    }
    setDeleting(pendingDelete.id);
    setError(null);
    try {
      await deleteModel(pendingDelete.id);
      message.success("模型及其预测结果已删除");
      setPendingDelete(null);
      await load();
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setDeleting(null);
    }
  };

  const columns = useMemo<ColumnsType<ModelRun>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        width: 220,
        fixed: "left",
        className: "model-name-column",
        render: (name: string, row) => (
          <span className="model-name">
            <strong>{name}</strong>
            {row.is_active && <Tag color="blue">生效</Tag>}
          </span>
        ),
      },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 140,
        className: "model-algorithm-column",
        render: (type: string) => modelLabel(type),
      },
      {
        title: "特征集",
        dataIndex: "feature_set",
        width: 160,
        className: "model-feature-column",
      },
      {
        title: "训练时间",
        dataIndex: "trained_at",
        width: 132,
        align: "center" as const,
        className: "time-cell model-time-column",
        render: (value: string | null) => (value ? formatDateTime(value) : "—"),
      },
      ...METRIC_COLUMNS.filter((column) =>
        visibleMetrics.includes(column.key),
      ).map((column) => ({
        title: column.label,
        key: column.key,
        width: column.width,
        align: "right" as const,
        className: "num-cell",
        // 排序在前端做：模型数量是个位到几十的量级，不值得为此改接口
        sorter: (a: ModelRun, b: ModelRun) => {
          const left = a[column.key];
          const right = b[column.key];
          if (left === null && right === null) return 0;
          if (left === null) return 1;
          if (right === null) return -1;
          return left - right;
        },
        render: (_: unknown, row: ModelRun) => metric(row[column.key]),
      })),
      {
        title: "操作",
        key: "actions",
        width: 170,
        align: "center" as const,
        fixed: "right",
        className: "model-action-column",
        render: (_: unknown, row: ModelRun) => (
          <span className="model-actions">
            {row.is_active ? (
              <span className="muted">当前生效</span>
            ) : (
              <Button
                size="small"
                type="link"
                loading={activating === row.id}
                onClick={() => void handleActivate(row.id)}
              >
                设为生效
              </Button>
            )}
            <Button
              size="small"
              type="link"
              danger
              loading={deleting === row.id}
              disabled={row.is_active}
              title={row.is_active ? "请先切换生效模型" : undefined}
              onClick={() => handleDelete(row)}
            >
              删除
            </Button>
          </span>
        ),
      },
    ],
    // handleActivate 只依赖 activating 与 load；指标列随勾选增删
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [activating, deleting, visibleMetrics],
  );

  /** 对比区：把选中模型按指标横向排开。 */
  const compareRows = useMemo(() => {
    const picked = models.filter((model) => selected.includes(model.id));
    return METRIC_COLUMNS.filter((column) =>
      visibleMetrics.includes(column.key),
    ).map((column) => ({
      key: column.key,
      label: column.label,
      hint: column.hint,
      values: picked.map((model) => ({
        id: model.id,
        name: model.name,
        value: model[column.key],
      })),
    }));
  }, [models, selected, visibleMetrics]);

  const picked = models.filter((model) => selected.includes(model.id));
  const activeCount = models.filter((model) => model.is_active).length;
  const activeModel = models.find((model) => model.is_active) ?? null;

  return (
    <PageFrame
      eyebrow="模型与评估"
      title="模型管理"
      description="查看全部已训练模型，按指标横向对比，并把其中一个设为生效。"
      actions={
        !loading && models.length > 0 ? (
          <span className="muted">
            共 {models.length} 个模型 ·{" "}
            {activeCount === 1 ? "1 个生效" : `${activeCount} 个生效`}
          </span>
        ) : undefined
      }
    >
      {error && (
        <Alert
          type="error"
          showIcon
          message={error}
          style={{ marginBottom: 16 }}
        />
      )}

      <SectionCard
        title="模型清单"
        extra={<span className="panel-kicker">① 已训练模型</span>}
      >
        {loading ? (
          <StateHint kind="loading" message="正在读取模型清单…" />
        ) : models.length === 0 ? (
          <Empty description="系统中还没有已训练模型。先接入仓库并完成分析，或前往训练页发起一次训练。">
            <Button
              type="primary"
              onClick={onGoTraining ?? (() => goTo({ view: "training" }))}
            >
              去训练页
            </Button>
          </Empty>
        ) : (
          <>
            <p className="muted" style={{ marginBottom: 12 }}>
              点击任一指标列头可排序；指标为「—」表示该模型尚未评估，排序时统一排在末尾。
            </p>
            <div className="metric-filter" style={{ marginBottom: 12 }}>
              <span className="muted" style={{ marginRight: 8 }}>
                显示指标：
              </span>
              <Checkbox.Group
                options={METRIC_COLUMNS.map((column) => ({
                  label: column.label,
                  value: column.key,
                }))}
                value={visibleMetrics}
                onChange={(values) => setVisibleMetrics(values as MetricKey[])}
              />
            </div>
            <Table<ModelRun>
              rowKey="id"
              className="model-table"
              size="small"
              dataSource={models}
              columns={columns}
              pagination={false}
              tableLayout="fixed"
              scroll={{ x: 1420 }}
              rowSelection={{
                fixed: true,
                selectedRowKeys: selected,
                onChange: (keys) => setSelected(keys as number[]),
              }}
            />
          </>
        )}
      </SectionCard>

      {models.length > 0 && (
        <SectionCard
          title="多模型对比"
          extra={<span className="panel-kicker">④ 多算法对比</span>}
        >
          {picked.length < 2 ? (
            <p className="muted">
              勾选两个及以上模型即可横向对比；当前已选 {picked.length} 个。
            </p>
          ) : (
            <div className="compare-wrap">
              <table className="compare-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    {picked.map((model) => (
                      <th key={model.id}>
                        {modelLabel(model.model_type)}
                        <span className="compare-sub">{model.name}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {compareRows.map((row) => (
                    <tr key={row.key}>
                      <th scope="row">
                        {row.label}
                        <span className="compare-hint">{row.hint}</span>
                      </th>
                      {row.values.map((item) => (
                        <td key={item.id}>{metric(item.value)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SectionCard>
      )}

      <SectionCard>
        <p className="muted">
          删除模型会连带移除它的预测结果；当前生效模型需要先切换到其他模型。
          训练新模型请前往训练页，本页不重复提供训练表单。
          本页只管理生效模型；评估与预测页可以单独选择分析模型，不会改变这里的生效状态。
        </p>
      </SectionCard>

      {activeModel && (
        <WorkflowNext
          step="05 · 预测与审查"
          title="生效模型已就绪，进入风险审查"
          description={`当前生效模型：${activeModel.name}。风险列表会按它的缺陷概率排序，并展示 Recall@20%LOC 与 Popt。`}
          actions={
            <>
              <Button type="primary" onClick={() => goTo({ view: "risks" })}>
                查看风险提交
              </Button>
              <Button
                className="soft-button"
                onClick={() => goTo({ view: "training" })}
              >
                继续训练模型
              </Button>
            </>
          }
        />
      )}

      <Modal
        open={pendingDelete !== null}
        title={
          pendingDelete ? `删除模型「${pendingDelete.name}」？` : "删除模型"
        }
        okText="确认删除"
        cancelText="取消"
        okButtonProps={{ danger: true }}
        confirmLoading={deleting !== null}
        onOk={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      >
        <p>
          删除会同时移除该模型记录、模型文件以及它产生的全部预测结果，且无法恢复。
        </p>
      </Modal>
    </PageFrame>
  );
}
