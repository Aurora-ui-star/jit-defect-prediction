import { Alert, App as AntApp, Button, Empty, Modal, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  deleteModel,
  fetchModels,
  modelLabel,
} from "../api/models";
import type { ModelRun } from "../api/models";
import { activateModel } from "../api/training";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { StateHint } from "../components/StateHint";
import { ModelFilterToolbar } from "../components/model/ModelFilterToolbar";
import type { ModelSourceKind } from "../components/model/ModelFilterToolbar";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import { DEMO_MODELS } from "../demo/mockConsoleData";
import { formatDateTime } from "../utils/format";
import {
  CLASSIC_MODEL_TYPES,
  compareModelsByDefault,
  featureSetOrder,
  modelOrderIndex,
} from "../utils/modelOrder";
import {
  featureSetLabel,
  metricText,
  modelDisplayName,
} from "../utils/modelTable";
import { formatRepositoryLabelById } from "../utils/repositoryLabel";
import { useAutoRefresh } from "../hooks/useAutoRefresh";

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
  const { demo, repo } = useConsoleState();
  const repositoryStore = useRepositories({ autoSelect: false });
  const [models, setModels] = useState<ModelRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activating, setActivating] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ModelRun | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [sourceKind, setSourceKind] = useState<ModelSourceKind>("repo");
  const [sourceValue, setSourceValue] = useState<string>("");
  const [algorithmCategory, setAlgorithmCategory] = useState<
    "all" | "classic" | "deep"
  >("all");
  const [featureSetFilter, setFeatureSetFilter] = useState<
    "all" | "kamei14" | "kamei14+semantic"
  >("all");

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

  // 训练完成后会广播数据变更；重新聚焦或回到本页时也自动重拉模型清单
  useAutoRefresh(() => {
    void load();
  });

  useEffect(() => {
    if (repo !== null) setSourceValue(String(repo));
  }, [repo]);

  const handleActivate = async (modelRunId: number) => {
    if (demo) {
      setModels((current) =>
        current.map((model) => ({
          ...model,
          is_active: model.id === modelRunId,
        })),
      );
      message.success("演示模式：仅在前端切换默认模型");
      return;
    }
    setActivating(modelRunId);
    setError(null);
    try {
      await activateModel(modelRunId);
      message.success("默认模型已切换");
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
      message.warning("当前默认模型不能直接删除，请先把其他模型设为默认");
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
        sorter: compareModelsByDefault,
        render: (_name: string, row) => (
          <span className="model-name">
            <strong>{modelDisplayName(row)}</strong>
            {row.is_active && <Tag color="blue">默认</Tag>}
          </span>
        ),
      },
      {
        title: "算法",
        dataIndex: "model_type",
        width: 140,
        className: "model-algorithm-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type),
        render: (type: string) => modelLabel(type),
      },
      {
        title: "特征集",
        dataIndex: "feature_set",
        width: 160,
        className: "model-feature-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          featureSetOrder(left.feature_set) - featureSetOrder(right.feature_set),
        render: (value: string) => featureSetLabel(value),
      },
      {
        title: "来源",
        dataIndex: "repository_id",
        width: 150,
        sorter: (left: ModelRun, right: ModelRun) => {
          const sequenceOf = (repositoryId: number | null | undefined) =>
            repositoryStore.items.find((item) => item.id === repositoryId)
              ?.sequence_no ?? Number.MAX_SAFE_INTEGER;
          return sequenceOf(left.repository_id) - sequenceOf(right.repository_id);
        },
        render: (value: number | null | undefined, row: ModelRun) => {
          const scope = row.scope ?? (value == null ? "global" : "repo");
          if (scope === "dataset") {
            return (
              <span className="model-source-cell">
                <Tag color="geekblue">数据集模型</Tag>
                <span className="muted">{row.dataset_key ?? "数据集"}</span>
              </span>
            );
          }
          if (scope === "global") return <Tag color="blue">全局模型</Tag>;
          return formatRepositoryLabelById(value, repositoryStore.items);
        },
      },
      {
        title: "训练时间",
        dataIndex: "trained_at",
        width: 132,
        align: "center" as const,
        className: "time-cell model-time-column",
        sorter: (left: ModelRun, right: ModelRun) =>
          (left.trained_at ?? "").localeCompare(right.trained_at ?? ""),
        render: (value: string | null) => (value ? formatDateTime(value) : "—"),
      },
      {
        title: "AUC",
        dataIndex: "auc",
        width: 100,
        align: "right" as const,
        className: "num-cell",
        sorter: (left: ModelRun, right: ModelRun) => {
          if (left.auc === null && right.auc === null) return 0;
          if (left.auc === null) return 1;
          if (right.auc === null) return -1;
          return left.auc - right.auc;
        },
        render: (_: unknown, row: ModelRun) => metricText(row.auc),
      },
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
              <span className="muted">当前默认</span>
            ) : (
              <Button
                size="small"
                type="link"
                loading={activating === row.id}
                onClick={() => void handleActivate(row.id)}
              >
                {row.scope === "dataset"
                  ? "设为默认"
                  : row.repository_id == null
                    ? "设为全局默认"
                    : "设为仓库默认"}
              </Button>
            )}
            <Button
              size="small"
              type="link"
              danger
              loading={deleting === row.id}
              disabled={row.is_active}
              title={row.is_active ? "请先切换默认模型" : undefined}
              onClick={() => handleDelete(row)}
            >
              删除
            </Button>
          </span>
        ),
      },
    ],
    // handleActivate 只依赖 activating 与 load
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [activating, deleting, repositoryStore.items],
  );


  // 每次训练都会追加一批模型；模型管理的“全部历史”保留用于删除/追溯，
  // 但默认视图只展示每个算法 × 特征集的最新版本，避免同一算法重复几十行。
  const filteredModels = useMemo(
    () =>
      models.filter((model) => {
        const scope = model.scope ?? (model.repository_id == null ? "global" : "repo");
        const repositoryMatches =
          sourceKind === "global"
            ? scope === "global"
            : sourceKind === "dataset"
              ? scope === "dataset"
              : scope !== "dataset" &&
                (sourceValue === "" ||
                  model.repository_id === Number(sourceValue));
        const categoryMatches =
          algorithmCategory === "all" ||
          (algorithmCategory === "classic"
            ? CLASSIC_MODEL_TYPES.has(model.model_type)
            : !CLASSIC_MODEL_TYPES.has(model.model_type));
        const featureSetMatches =
          featureSetFilter === "all" || model.feature_set === featureSetFilter;
        return repositoryMatches && categoryMatches && featureSetMatches;
      }),
    [models, sourceKind, sourceValue, algorithmCategory, featureSetFilter],
  );

  const latestModels = useMemo(() => {
    const latest = new Map<string, ModelRun>();
    for (const model of filteredModels) {
      const scope = model.scope ?? (model.repository_id == null ? "global" : "repo");
      const owner = scope === "dataset" ? (model.dataset_key ?? "dataset") : scope;
      const key = `${owner}:${model.repository_id ?? "-"}:${model.model_type}:${model.feature_set}`;
      const previous = latest.get(key);
      const currentTime = model.trained_at ?? "";
      const previousTime = previous?.trained_at ?? "";
      if (
        previous === undefined ||
        currentTime > previousTime ||
        (currentTime === previousTime && model.id > previous.id) ||
        model.is_active
      ) {
        latest.set(key, model);
      }
    }
    return [...latest.values()];
  }, [filteredModels]);

  const displayModels = (showHistory ? filteredModels : latestModels)
    .slice()
    .sort(compareModelsByDefault);
  const hiddenHistoryCount = filteredModels.length - latestModels.length;

  const repositoryOptions = useMemo(
    () =>
      [...new Set(
        models
          .map((model) => model.repository_id)
          .filter((id): id is number => id !== null && id !== undefined),
      )]
        .sort((left, right) => {
          const leftRepo = repositoryStore.items.find((item) => item.id === left);
          const rightRepo = repositoryStore.items.find((item) => item.id === right);
          const leftSequence = leftRepo?.sequence_no ?? Number.MAX_SAFE_INTEGER;
          const rightSequence = rightRepo?.sequence_no ?? Number.MAX_SAFE_INTEGER;
          return leftSequence - rightSequence || left - right;
        })
        .map((id) => ({
          value: String(id),
          label: formatRepositoryLabelById(id, repositoryStore.items),
        })),
    [models, repositoryStore.items],
  );

  const datasetOptions = useMemo(
    () =>
      [...new Set(
        models
          .filter((model) => model.scope === "dataset" && model.dataset_key)
          .map((model) => model.dataset_key as string),
      )].map((key) => ({ value: key, label: key })),
    [models],
  );

  const activeCount = models.filter((model) => model.is_active).length;
  const activeModel = models.find((model) => model.is_active) ?? null;

  return (
    <PageFrame
      eyebrow="模型与评估"
      title="模型管理"
      description="按指标横向对比，并为仓库或全局设置默认模型。"
      actions={
        !loading && models.length > 0 ? (
          <span className="muted">
            共 {models.length} 个模型 · 当前显示 {displayModels.length} 条 ·{" "}
            {activeCount === 1 ? "1 个默认" : `${activeCount} 个默认`}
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
            <ModelFilterToolbar
              sourceKind={sourceKind}
              onSourceKindChange={(kind) => {
                setSourceKind(kind);
                setSourceValue(
                  kind === "repo"
                    ? repositoryOptions[0]?.value ?? ""
                    : kind === "dataset"
                      ? datasetOptions[0]?.value ?? ""
                      : "",
                );
              }}
              sourceOptions={
                sourceKind === "dataset" ? datasetOptions : repositoryOptions
              }
              sourceValue={sourceKind === "global" ? undefined : sourceValue}
              onSourceChange={(value) => {
                setSourceValue(value);
                if (sourceKind === "repo" && value !== "") {
                  setConsoleState({ repo: Number(value) });
                }
              }}
              sourceDisabled={sourceKind === "global"}
              sourcePlaceholder={
                sourceKind === "global" ? "全局模型无需选择" : "请选择"
              }
              algorithmCategory={algorithmCategory}
              onAlgorithmCategoryChange={setAlgorithmCategory}
              featureSetFilter={featureSetFilter}
              onFeatureSetFilterChange={setFeatureSetFilter}
              showHistory={showHistory}
              onShowHistoryChange={(checked) => {
                setShowHistory(checked);
              }}
              hiddenHistoryCount={hiddenHistoryCount}
              onReset={() => {
                setSourceKind("repo");
                setSourceValue(
                  repo === null ? repositoryOptions[0]?.value ?? "" : String(repo),
                );
                setAlgorithmCategory("all");
                setFeatureSetFilter("all");
                setShowHistory(false);
              }}
            />
            <Table<ModelRun>
              rowKey="id"
              className="model-table"
              size="small"
              dataSource={displayModels}
              columns={columns}
              pagination={false}
              tableLayout="fixed"
              scroll={{ x: 940 }}
            />
          </>
        )}
      </SectionCard>

      <SectionCard>
        <p className="muted">
          删除模型会连带移除它的预测结果；当前默认模型需要先切换到其他模型。
          训练新模型请前往训练页，本页不重复提供训练表单。
          默认模型用于该仓库没有预测结果时的审查兜底；预测页实际选择的模型会成为该仓库当前的审查模型。
        </p>
      </SectionCard>

      {activeModel && (
        <WorkflowNext
          step="05 · 预测与审查"
          title="默认模型已就绪，进入风险审查"
          description={`当前默认模型：${activeModel.name}。风险列表会优先使用该仓库最近一次预测的模型，并展示 Recall@20%LOC 与 Popt。`}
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
