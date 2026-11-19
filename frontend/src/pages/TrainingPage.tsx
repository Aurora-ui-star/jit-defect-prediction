import {
  Alert,
  Button,
  Card,
  Checkbox,
  InputNumber,
  Segmented,
  Select,
  Switch,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { modelLabel } from "../api/models";
import type { FeatureSet } from "../api/samples";
import {
  activateModel,
  fetchAlgorithms,
  fetchTrainingBatch,
  fetchTrainingComparison,
  startTraining,
  startTrainingComparison,
  trainDatasetModel,
  trainGlobalModel,
} from "../api/training";
import type {
  AlgorithmMeta,
  ComparisonStatus,
  ModelMetrics,
  ParamMeta,
  TrainingBatch,
  TrainingModelState,
} from "../api/training";
import { EpochChart } from "../components/charts/EpochChart";
import { PageFrame } from "../components/console/PageFrame";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import { StateHint } from "../components/StateHint";
import { usePersistedSetting } from "../hooks/usePersistedSetting";
import { buildDemoTrainingBatch } from "../demo/mockConsoleData";
import { modelOrderIndex } from "../utils/modelOrder";
import {
  MODEL_METRIC_COLUMNS,
  metricText,
  modelDisplayName,
} from "../utils/modelTable";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import { notifyDataChanged } from "../hooks/useAutoRefresh";

/** 轮询间隔：训练在 worker 里跑，2 秒足够跟上状态又不至于打爆接口。 */
const POLL_INTERVAL_MS = 2000;
/** 连续失败多少次后降速重试：后端忙或重启时页面不能就此假死。 */
const MAX_POLL_FAILURES = 5;
/** 降速后的轮询间隔。 */
const SLOW_POLL_INTERVAL_MS = 10000;

/** 允许的训练集比例区间，与后端校验一致。 */
const TRAIN_RATIO_MIN = 0.5;
const TRAIN_RATIO_MAX = 0.9;

/** 公开数据集训练固定的特征集：数据集自带的就是 Kamei 14 维。 */
const DATASET_FEATURE_SET: FeatureSet = "kamei14";

/**
 * 数据集模式下深度模型的默认超参：数据集没有历史序列，模型退化为单行前馈网络，
 * 几十万行样本上先把轮数与学习率调小一档，保证「跑得动」。
 */
const DATASET_DEEP_DEFAULTS: Record<string, Record<string, number>> = {
  dnn: { epochs: 10, learning_rate: 0.005, hidden: 32 },
  cnn: { epochs: 10, learning_rate: 0.005, hidden: 32 },
  lstm: { epochs: 10, learning_rate: 0.005, hidden: 32 },
  transformer: { epochs: 10, learning_rate: 0.005, hidden: 32 },
};

const FEATURE_SET_OPTIONS: { value: FeatureSet; label: string }[] = [
  { value: "kamei14", label: "仅 Kamei 14 维" },
  { value: "kamei14+semantic", label: "14 维 + 代码语义" },
];

type ComparisonMetricKey = keyof Pick<ModelMetrics, "auc" | "f1" | "precision" | "mcc" | "recall_at_20pct_loc" | "popt">;

const COMPARISON_METRICS: { key: ComparisonMetricKey; label: string }[] = [
  { key: "auc", label: "AUC" },
  { key: "f1", label: "F1" },
  { key: "precision", label: "Precision" },
  { key: "mcc", label: "MCC" },
  { key: "recall_at_20pct_loc", label: "Recall@20%LOC" },
  { key: "popt", label: "Popt" },
];

type ComparisonPair = {
  key: string;
  label: string;
  expert: TrainingModelState | null;
  semantic: TrainingModelState | null;
  status: string;
};

/** 指标格式化：null 显示「—」，不能当 0 显示。 */
function metricDelta(
  expert: TrainingModelState | null,
  semantic: TrainingModelState | null,
  key: ComparisonMetricKey,
): number | null {
  const before = expert?.metrics?.[key];
  const after = semantic?.metrics?.[key];
  return before === null || before === undefined || after === null || after === undefined
    ? null
    : after - before;
}

function deltaTag(delta: number | null) {
  if (delta === null) return <span className="muted">—</span>;
  if (Math.abs(delta) < 0.0005) return <Tag>持平</Tag>;
  return (
    <Tag color={delta > 0 ? "green" : "red"}>
      {delta > 0 ? "+" : ""}
      {delta.toFixed(3)}
    </Tag>
  );
}

/** 状态色：与既有风险等级体例区分开，这里表达的是任务状态而非风险。 */
function statusTag(status: string) {
  const color =
    status === "DONE" ? "green" : status === "FAILED" ? "red" : status === "RUNNING" ? "blue" : "default";
  return <Tag color={color}>{status}</Tag>;
}

/** 单个参数的输入控件，完全按元数据的 type 决定。 */
function ParamInput({
  meta,
  value,
  onChange,
  invalid,
}: {
  meta: ParamMeta;
  value: number | string | boolean;
  onChange: (next: number | string | boolean) => void;
  invalid: boolean;
}) {
  if (meta.type === "bool") {
    return (
      <Switch
        aria-label={meta.label}
        checked={Boolean(value)}
        onChange={(checked) => onChange(checked)}
      />
    );
  }
  if (meta.type === "choice") {
    return (
      <Select
        aria-label={meta.label}
        style={{ width: "100%" }}
        value={String(value)}
        onChange={(next) => onChange(next)}
        options={(meta.choices ?? []).map((choice) => ({ value: choice, label: choice }))}
      />
    );
  }
  return (
    <div className="algo-param-control">
      <InputNumber
        aria-label={meta.label}
        style={{ width: "100%" }}
        status={invalid ? "error" : undefined}
        value={typeof value === "number" ? value : Number(value)}
        // 不传 min/max：由页面校验统一拦并给出可读提示。
        // 交给组件硬拦的话，用户连越界数字都敲不进去，也就看不到"为什么"。
        step={meta.step ?? undefined}
        precision={meta.type === "int" ? 0 : undefined}
        onChange={(next) => {
          if (next === null) return;
          onChange(next);
        }}
      />
      {meta.min !== null && meta.max !== null && (
        <span className="algo-param-range">
          允许 {meta.min}–{meta.max}
        </span>
      )}
    </div>
  );
}

/** 判断一个参数值是否越界 / 非法。 */
function paramInvalid(meta: ParamMeta, value: number | string | boolean | undefined): boolean {
  if (value === undefined) return true;
  if (meta.type === "int" || meta.type === "float") {
    const num = Number(value);
    if (!Number.isFinite(num)) return true;
    if (meta.min !== null && num < meta.min) return true;
    if (meta.max !== null && num > meta.max) return true;
    return false;
  }
  if (meta.type === "choice") {
    return !(meta.choices ?? []).includes(String(value));
  }
  return false;
}

/**
 * 训练页（九宫格 ④）。
 *
 * 契约见 `openspec/changes/add-training-console/design.md`。
 *
 * 算法勾选与参数表单**完全由 `GET /algorithms` 驱动**——后端新增算法或参数时，
 * 这里一行都不用改。硬编码算法名会让「算法库」这一格看起来是写死的页面，
 * 而不是可扩展的平台。
 */
export function TrainingPage() {
  // 与数据集页共用同一份「当前仓库」，切页面不必重选
  const consoleState = useConsoleState();
  const repositoryId = consoleState.repo;
  const featureSet = consoleState.featureSet;
  const { items: repositories } = useRepositories();

  const [algorithms, setAlgorithms] = useState<AlgorithmMeta[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [params, setParams] = useState<Record<string, Record<string, number | string | boolean>>>(
    {},
  );
  const [trainRatio, setTrainRatio] = usePersistedSetting<number>(
    "training.train_ratio",
    0.8,
  );

  const [batch, setBatch] = useState<TrainingBatch | null>(null);
  const [lastBatches, setLastBatches] = usePersistedSetting<Record<string, string>>(
    "training.last_batches",
    {},
  );
  // 对比训练同样按仓库保存最近一次 comparison_id；页面卸载后回来要能恢复结果，
  // 否则用户会误以为训练记录被清掉了。
  const [lastComparisons, setLastComparisons] = usePersistedSetting<Record<string, string>>(
    "training.last_comparisons",
    {},
  );
  const [comparison, setComparison] = useState<ComparisonStatus | null>(null);
  const [comparisonId, setComparisonId] = useState<string | null>(null);
  const [comparisonStarting, setComparisonStarting] = useState(false);
  const [comparisonError, setComparisonError] = useState<string | null>(null);
  const [comparisonMetric, setComparisonMetric] = useState<ComparisonMetricKey>("auc");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [pollStopped, setPollStopped] = useState<string | null>(null);
  const [pollWarning, setPollWarning] = useState<string | null>(null);
  const [activating, setActivating] = useState<number | null>(null);

  // 公开数据集训练：选一个数据集即可脱离仓库训练（自带 14 维特征与标签）
  const [trainSource, setTrainSource] = useState<"repo" | "dataset">("repo");
  const [datasetId, setDatasetId] = useState<number | null>(null);
  const [datasetTraining, setDatasetTraining] = useState(false);
  const [datasetError, setDatasetError] = useState<string | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(true);
  const [datasetsError, setDatasetsError] = useState<string | null>(null);

  const failuresRef = useRef(0);
  /** 记住算法接口给的默认值：切换训练来源时用来还原。 */
  const repoDefaultsRef = useRef<Record<string, Record<string, number | string | boolean>>>({});
  /** 是否在本仓库训练完成后顺带重训全局兜底模型 */
  const [includeGlobal, setIncludeGlobal] = useState(false);
  const [globalBusy, setGlobalBusy] = useState(false);
  const [globalNote, setGlobalNote] = useState<string | null>(null);
  const includeGlobalRef = useRef(false);
  const globalRequestedRef = useRef(false);

  // 数据集清单：只在挂载时拉一次；切页面回来会重新挂载，足够跟上新上传的数据集
  useEffect(() => {
    let cancelled = false;
    setDatasetsLoading(true);
    fetchDatasets()
      .then((data) => {
        if (cancelled) return;
        setDatasets(data.items);
        setDatasetsError(null);
      })
      .catch((cause) => {
        if (cancelled) return;
        setDatasetsError(asApiError(cause).message);
      })
      .finally(() => {
        if (!cancelled) setDatasetsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // 算法清单：拿到后用默认值预填参数，并默认全选（与后端「不传即全部」的行为一致）
  useEffect(() => {
    fetchAlgorithms()
      .then((data) => {
        setAlgorithms(data.algorithms);
        setSelected(data.algorithms.map((item) => item.key));
        const defaults: Record<string, Record<string, number | string | boolean>> = {};
        for (const algorithm of data.algorithms) {
          defaults[algorithm.key] = Object.fromEntries(
            algorithm.params.map((param) => [param.key, param.default]),
          );
        }
        setParams(defaults);
        repoDefaultsRef.current = defaults;
      })
      .catch((cause) => setError(asApiError(cause).message));
  }, []);

  const ratioInvalid = trainRatio < TRAIN_RATIO_MIN || trainRatio > TRAIN_RATIO_MAX;

  /** 任一被选中算法的参数非法即不可提交。 */
  const paramsInvalid = useMemo(() => {
    const bad = new Set<string>();
    for (const algorithm of algorithms) {
      if (!selected.includes(algorithm.key)) continue;
      for (const param of algorithm.params) {
        if (paramInvalid(param, params[algorithm.key]?.[param.key])) {
          bad.add(`${algorithm.key}.${param.key}`);
        }
      }
    }
    return bad;
  }, [algorithms, selected, params]);

  const canSubmit =
    (trainSource === "dataset" ? datasetId !== null : repositoryId !== null) &&
    selected.length > 0 &&
    !ratioInvalid &&
    paramsInvalid.size === 0;

  /** 切换训练来源：深度模型在两种模式下的默认超参不同，切换时按模式重填。 */
  const switchSource = (next: "repo" | "dataset") => {
    if (next === trainSource) return;
    setTrainSource(next);
    setParams((current) => {
      const merged: Record<string, Record<string, number | string | boolean>> = {};
      for (const algorithm of algorithms) {
        const defaults = { ...(repoDefaultsRef.current[algorithm.key] ?? {}) };
        if (next === "dataset") {
          Object.assign(defaults, DATASET_DEEP_DEFAULTS[algorithm.key] ?? {});
        }
        merged[algorithm.key] = { ...(current[algorithm.key] ?? {}), ...defaults };
      }
      return merged;
    });
  };

  const setParamValue = (modelKey: string, paramKey: string, value: number | string | boolean) => {
    setParams((current) => ({
      ...current,
      [modelKey]: { ...(current[modelKey] ?? {}), [paramKey]: value },
    }));
  };

  const toggleAlgorithm = (key: string, checked: boolean) => {
    setSelected((current) =>
      checked ? [...current, key] : current.filter((item) => item !== key),
    );
  };

  /** 训练完成后按需重训全局模型：样本由后端封顶，避免耗时失控。 */
  const runGlobalTraining = useCallback(async () => {
    setGlobalBusy(true);
    setGlobalNote(null);
    try {
      const model = await trainGlobalModel({ feature_set: featureSet });
      setGlobalNote(
        `全局模型已更新：${model.name}（AUC ${model.auc === null ? "—" : model.auc.toFixed(3)}）`,
      );
      notifyDataChanged();
    } catch (cause) {
      setGlobalNote(`全局模型训练失败：${asApiError(cause).message}`);
    } finally {
      setGlobalBusy(false);
    }
  }, [featureSet]);

  /** 轮询批次进度；进入终态后停止，读取失败只降速重试、不再让页面假死。 */
  const poll = useCallback(async (batchId: string) => {
    try {
      const data = await fetchTrainingBatch(batchId);
      failuresRef.current = 0;
      setPollWarning(null);
      setBatch(data);
      if (data.status === "DONE" || data.status === "FAILED") {
        setPollStopped("finished");
        if (
          data.status === "DONE" &&
          includeGlobalRef.current &&
          !globalRequestedRef.current
        ) {
          globalRequestedRef.current = true;
          void runGlobalTraining();
        }
        // 训练完成后模型清单/评估指标都变了，通知其它页面自动刷新
        notifyDataChanged();
      }
    } catch (cause) {
      failuresRef.current += 1;
      if (failuresRef.current >= MAX_POLL_FAILURES) {
        setPollWarning(asApiError(cause).message || "读取训练进度失败");
      }
    }
  }, [runGlobalTraining]);

  // 轮询：只在「已发起且未终态」时启动；连接不稳时自动降速继续重试
  useEffect(() => {
    if (!batch || pollStopped) return;
    const batchId = batch.batch_id;
    const delay = pollWarning ? SLOW_POLL_INTERVAL_MS : POLL_INTERVAL_MS;
    const timer = window.setInterval(() => {
      void poll(batchId);
    }, delay);
    return () => window.clearInterval(timer);
  }, [batch, pollStopped, poll, pollWarning]);

  // 切走页面后组件会卸载；回来时按仓库恢复最近一次训练批次，
  // 否则训练结果看起来“消失了”，只能靠重复训练重新生成。
  useEffect(() => {
    if (repositoryId === null || batch !== null) return;
    const batchId = lastBatches[String(repositoryId)];
    if (!batchId) return;
    let cancelled = false;
    fetchTrainingBatch(batchId)
      .then((data) => {
        if (cancelled || data.repository_id !== repositoryId) return;
        setBatch(data);
        if (data.status === "DONE" || data.status === "FAILED") {
          setPollStopped("finished");
        }
      })
      .catch(() => {
        // 历史批次可能已被清理；恢复失败时保持空白，不阻断新训练
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, batch, lastBatches]);

  // 切换仓库或重新进入页面时，优先恢复该仓库最近一次对比批次。
  // 只依赖 repositoryId：对比完成后 comparisonId 会清空，不能因此再次触发恢复；
  // localStorage 中保存的是批次 ID，返回页面时由下面的轮询 effect 重新拉取结果。
  useEffect(() => {
    setComparison(null);
    setComparisonError(null);
    setComparisonId(
      repositoryId === null ? null : (lastComparisons[String(repositoryId)] ?? null),
    );
    // lastComparisons 只在开始新对比时变化；把它放进依赖会让完成的对比被反复重拉。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repositoryId]);

  // 对比训练是两条批次，单独轮询；两侧都到终态后停止。
  useEffect(() => {
    if (!comparisonId) return;
    let cancelled = false;
    let timer = 0;
    const tick = async () => {
      try {
        const data = await fetchTrainingComparison(comparisonId);
        if (cancelled) return;
        setComparison(data);
        if (
          data.batches.every(
            (item) => item.status === "DONE" || item.status === "FAILED",
          )
        ) {
          window.clearInterval(timer);
          setComparisonId(null);
        }
      } catch (cause) {
        if (cancelled) return;
        setComparisonError(asApiError(cause).message);
        setComparisonId(null);
      }
    };
    void tick();
    timer = window.setInterval(() => void tick(), POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [comparisonId]);

  const handleTrain = async () => {
    if (!canSubmit) return;
    if (trainSource === "dataset") {
      await handleDatasetTrain();
      return;
    }
    if (repositoryId === null) return;
    setSubmitting(true);
    setError(null);
    setPollStopped(null);
    setGlobalNote(null);
    globalRequestedRef.current = false;
    failuresRef.current = 0;
    try {
      if (consoleState.demo) {
        setBatch(
          buildDemoTrainingBatch({
            repositoryId,
            featureSet,
            models: selected,
            trainRatio,
          }),
        );
        setPollStopped("finished");
        return;
      }
      const hyperparams = Object.fromEntries(
        selected.map((key) => [key, params[key] ?? {}]),
      );
      const started = await startTraining(repositoryId, {
        feature_set: featureSet,
        models: selected,
        train_ratio: trainRatio,
        hyperparams,
      });
      setLastBatches((current) => ({
        ...current,
        [String(repositoryId)]: started.batch_id,
      }));
      setBatch({
        batch_id: started.batch_id,
        repository_id: repositoryId,
        status: started.status,
        message: null,
        config: {
          feature_set: featureSet,
          models: selected,
          train_ratio: trainRatio,
          hyperparams,
        },
        split: null,
        models: [],
      });
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setSubmitting(false);
    }
  };

  /** 用公开数据集训练：特征与标签都来自数据集本身，训练产物是跨仓库模型。 */
  const handleDatasetTrain = async () => {
    if (datasetId === null) return;
    setDatasetTraining(true);
    setDatasetError(null);
    setPollStopped(null);
    failuresRef.current = 0;
    // 深度模型的超参由上面同一组算法卡片收集；取第一个被勾选的深度模型的设置
    const deepKey = selected.find((key) => key in DATASET_DEEP_DEFAULTS);
    const deepParams = deepKey ? (params[deepKey] ?? {}) : {};
    try {
      const started = await trainDatasetModel({
        dataset_id: datasetId,
        models: selected,
        train_ratio: trainRatio,
        ...(deepKey
          ? {
              epochs: Number(deepParams.epochs ?? DATASET_DEEP_DEFAULTS[deepKey].epochs),
              learning_rate: Number(
                deepParams.learning_rate ?? DATASET_DEEP_DEFAULTS[deepKey].learning_rate,
              ),
              hidden: Number(deepParams.hidden ?? DATASET_DEEP_DEFAULTS[deepKey].hidden),
            }
          : {}),
      });
      setBatch({
        batch_id: started.batch_id,
        repository_id: null,
        status: started.status,
        message: null,
        config: {
          feature_set: DATASET_FEATURE_SET,
          models: started.models,
          train_ratio: trainRatio,
          hyperparams: {},
          dataset_id: started.dataset_id,
          scope: "dataset",
        },
        split: started.split,
        models: [],
      });
    } catch (cause) {
      setDatasetError(asApiError(cause).message);
    } finally {
      setDatasetTraining(false);
    }
  };

  const handleCompare = async () => {
    if (repositoryId === null || !canSubmit) return;
    setComparisonStarting(true);
    setComparisonError(null);
    setComparison(null);
    try {
      if (consoleState.demo) {
        const expert = buildDemoTrainingBatch({
          repositoryId,
          featureSet: "kamei14",
          models: selected,
          trainRatio,
        });
        const semantic = buildDemoTrainingBatch({
          repositoryId,
          featureSet: "kamei14+semantic",
          models: selected,
          trainRatio,
        });
        setComparison({
          comparison_id: "demo-comparison",
          batches: [expert, semantic],
        });
        return;
      }
      const hyperparams = Object.fromEntries(
        selected.map((key) => [key, params[key] ?? {}]),
      );
      const started = await startTrainingComparison(repositoryId, {
        models: selected,
        train_ratio: trainRatio,
        hyperparams,
      });
      setLastComparisons((current) => ({
        ...current,
        [String(repositoryId)]: started.comparison_id,
      }));
      setComparisonId(started.comparison_id);
    } catch (cause) {
      setComparisonError(asApiError(cause).message);
    } finally {
      setComparisonStarting(false);
    }
  };

  const handleActivate = async (modelRunId: number) => {
    if (consoleState.demo) {
      setBatch((current) =>
        current
          ? {
              ...current,
              models: current.models.map((model) => ({
                ...model,
                is_active: model.model_run_id === modelRunId,
              })),
            }
          : current,
      );
      setConsoleState({ model: modelRunId });
      return;
    }
    setActivating(modelRunId);
    setError(null);
    try {
      await activateModel(modelRunId);
      setConsoleState({ model: modelRunId });
      // 生效状态是全局唯一的，重新拉一次批次比本地打补丁更可靠
      if (batch) setBatch(await fetchTrainingBatch(batch.batch_id));
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setActivating(null);
    }
  };

  const columns = useMemo<ColumnsType<TrainingModelState>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        sorter: (left: TrainingModelState, right: TrainingModelState) =>
          modelOrderIndex(left.key) - modelOrderIndex(right.key),
        render: (name: string, row) => (
          <strong>
            {modelDisplayName({ name: name ?? row.name ?? row.key, model_type: row.key })}
          </strong>
        ),
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 100,
        align: "center" as const,
        render: (status: string, row) =>
          row.error ? (
            <Tag color="red" title={row.error}>
              失败
            </Tag>
          ) : (
            statusTag(status)
          ),
      },
      ...MODEL_METRIC_COLUMNS.map((metric) => ({
        title: metric.label,
        key: metric.key,
        width: 110,
        align: "right" as const,
        className: "num-cell",
        render: (_: unknown, row: TrainingModelState) =>
          metricText(row.metrics?.[metric.key]),
      })),
      {
        title: "生效",
        key: "active",
        width: 110,
        align: "center" as const,
        render: (_: unknown, row: TrainingModelState) =>
          row.is_active ? (
            <Tag color="blue">当前默认</Tag>
          ) : (
            <Button
              size="small"
              disabled={row.model_run_id === null || row.status !== "DONE"}
              loading={activating === row.model_run_id}
              onClick={() => row.model_run_id !== null && void handleActivate(row.model_run_id)}
            >
              设为默认
            </Button>
          ),
      },
    ],
    // handleActivate 只依赖 batch 与 activating，随下面两个依赖即可
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [batch, activating],
  );

  const comparisonPairs = useMemo<ComparisonPair[]>(() => {
    if (!comparison) return [];
    const expertBatch = comparison.batches.find(
      (item) => item.config.feature_set === "kamei14",
    );
    const semanticBatch = comparison.batches.find(
      (item) => item.config.feature_set === "kamei14+semantic",
    );
    const keys = new Set([
      ...(expertBatch?.models.map((model) => model.key) ?? []),
      ...(semanticBatch?.models.map((model) => model.key) ?? []),
    ]);
    return [...keys]
      .sort((left, right) => modelOrderIndex(left) - modelOrderIndex(right))
      .map((key) => {
      const expert = expertBatch?.models.find((model) => model.key === key) ?? null;
      const semantic = semanticBatch?.models.find((model) => model.key === key) ?? null;
      const statuses = [expert?.status, semantic?.status].filter(
        (item): item is NonNullable<typeof item> => Boolean(item),
      );
      const status = statuses.includes("FAILED")
        ? "FAILED"
        : statuses.length === 2 && statuses.every((item) => item === "DONE")
          ? "DONE"
          : statuses.includes("RUNNING")
            ? "RUNNING"
            : "PENDING";
        return { key, label: modelLabel(key), expert, semantic, status };
      });
  }, [comparison]);

  const comparisonSummary = useMemo(() => {
    const values = comparisonPairs
      .map((pair) => ({
        pair,
        delta: metricDelta(pair.expert, pair.semantic, comparisonMetric),
      }))
      .filter((item) => item.delta !== null);
    const average = (items: number[]) =>
      items.length ? items.reduce((sum, item) => sum + item, 0) / items.length : null;
    const expertValues = comparisonPairs
      .map((pair) => pair.expert?.metrics?.[comparisonMetric])
      .filter((item): item is number => item !== null && item !== undefined);
    const semanticValues = comparisonPairs
      .map((pair) => pair.semantic?.metrics?.[comparisonMetric])
      .filter((item): item is number => item !== null && item !== undefined);
    const best = comparisonPairs
      .map((pair) => ({ pair, value: pair.semantic?.metrics?.[comparisonMetric] }))
      .filter((item): item is { pair: ComparisonPair; value: number } => item.value !== null && item.value !== undefined)
      .sort((left, right) => right.value - left.value)[0];
    return {
      improved: values.filter((item) => (item.delta ?? 0) > 0.0005).length,
      degraded: values.filter((item) => (item.delta ?? 0) < -0.0005).length,
      averageExpert: average(expertValues),
      averageSemantic: average(semanticValues),
      best,
      total: values.length,
    };
  }, [comparisonPairs, comparisonMetric]);

  const comparisonColumns = useMemo<ColumnsType<ComparisonPair>>(
    () => [
      {
        title: "模型",
        key: "model",
        width: 180,
        render: (_: unknown, row) => <strong>{row.label}</strong>,
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 100,
        align: "center" as const,
        render: (status: string) => statusTag(status),
      },
      {
        title: "仅专家特征",
        key: "expert",
        width: 130,
        align: "right" as const,
        className: "num-cell",
        render: (_: unknown, row) =>
          metricText(row.expert?.metrics?.[comparisonMetric]),
      },
      {
        title: "专家 + 语义",
        key: "semantic",
        width: 130,
        align: "right" as const,
        className: "num-cell",
        render: (_: unknown, row) =>
          metricText(row.semantic?.metrics?.[comparisonMetric]),
      },
      {
        title: "变化",
        key: "delta",
        width: 110,
        align: "center" as const,
        render: (_: unknown, row) =>
          deltaTag(metricDelta(row.expert, row.semantic, comparisonMetric)),
      },
      {
        title: "结论",
        key: "verdict",
        width: 120,
        render: (_: unknown, row) => {
          const delta = metricDelta(row.expert, row.semantic, comparisonMetric);
          if (delta === null) return <span className="muted">—</span>;
          if (Math.abs(delta) < 0.0005) return <Tag>基本持平</Tag>;
          return <Tag color={delta > 0 ? "green" : "red"}>{delta > 0 ? "语义更好" : "仅专家更好"}</Tag>;
        },
      },
    ],
    [comparisonMetric],
  );

  const classicAlgorithms = algorithms.filter((item) => item.category === "classic");
  const deepAlgorithms = algorithms.filter((item) => item.category === "deep");
  const orderedBatchModels = useMemo(
    () =>
      [...(batch?.models ?? [])].sort(
        (left, right) =>
          modelOrderIndex(left.key) - modelOrderIndex(right.key) ||
          left.name.localeCompare(right.name),
      ),
    [batch],
  );
  const hasCompletedModel =
    batch?.models.some(
      (model) => model.status === "DONE" && model.model_run_id !== null,
    ) ?? false;
  const hasActiveModel = batch?.models.some((model) => model.is_active) ?? false;

  return (
    <PageFrame
        eyebrow="模型与评估"
        title="模型训练"
        description="选择特征集、算法与超参数，指定训练集比例后发起训练；训练过程中可查看逐轮曲线，完成后可切换默认模型。"
        actions={
          batch?.split && (
            <span className="muted">
              实际切分：训练 {batch.split.train_samples} 条 / 测试 {batch.split.test_samples} 条
            </span>
          )
        }
      >

      {repositories.length === 0 && (
        <Alert
          type="info"
          showIcon
          message="还没有可训练的仓库。先接入公开仓库并等待解析完成，再回来选择算法。"
          action={
            <Button size="small" onClick={() => goTo({ view: "repositories" })}>
              去接入仓库
            </Button>
          }
        />
      )}

      <Card className="panel-card" title="训练配置" extra={<span className="panel-kicker">④ 模型训练</span>}>
        <div className="training-source-switch">
          <Segmented
            aria-label="训练来源"
            value={trainSource}
            onChange={(value) => switchSource(value as "repo" | "dataset")}
            options={[
              { label: "仓库训练", value: "repo" },
              { label: "公开数据集训练", value: "dataset" },
            ]}
          />
        </div>
        <div className="training-config-grid">
          {trainSource === "dataset" ? (
            <label className="ui-field">
              <span className="ui-field-label">数据集</span>
              <Select
                data-testid="dataset-select"
                aria-label="选择数据集"
                style={{ width: "100%" }}
                placeholder="选择数据集"
                loading={datasetsLoading}
                value={datasetId ?? undefined}
                onChange={(value) => setDatasetId(value)}
                options={datasets.map((dataset) => ({
                  value: dataset.id,
                  label: `${dataset.name}（${dataset.dataset_key} · ${dataset.sample_count} 条）`,
                }))}
              />
            </label>
          ) : (
            <>
              <label className="ui-field">
                <span className="ui-field-label">仓库</span>
                <Select
                  aria-label="仓库"
                  style={{ width: "100%" }}
                  value={repositoryId ?? undefined}
                  placeholder="选择仓库"
                  onChange={(value) => {
                    setConsoleState({ repo: value });
                    setBatch(null);
                    setPollStopped(null);
                  }}
                  options={repositories.map((repo) => ({
                    value: repo.id,
                    label: formatRepositoryLabel(repo),
                  }))}
                />
              </label>
              <label className="ui-field">
                <span className="ui-field-label">特征集</span>
                <Select
                  aria-label="特征集"
                  style={{ width: "100%" }}
                  value={featureSet}
                  onChange={(value) => setConsoleState({ featureSet: value })}
                  options={FEATURE_SET_OPTIONS}
                />
              </label>
            </>
          )}
          <label className="ui-field">
            <span className="ui-field-label">训练集比例</span>
            <InputNumber
              aria-label="训练集比例"
              style={{ width: "100%" }}
              // 同上：不用 min/max 硬拦，越界时给出「允许 0.5 ~ 0.9」的明确提示
              step={0.05}
              precision={2}
              status={ratioInvalid ? "error" : undefined}
              value={trainRatio}
              onChange={(next) => next !== null && setTrainRatio(next)}
            />
            <span className={ratioInvalid ? "field-error" : "muted"}>
              允许 {TRAIN_RATIO_MIN} ~ {TRAIN_RATIO_MAX}
            </span>
          </label>
        </div>

        {trainSource === "repo" && (
          <div className="train-global-row">
            <Checkbox
              checked={includeGlobal}
              onChange={(event) => {
                setIncludeGlobal(event.target.checked);
                includeGlobalRef.current = event.target.checked;
              }}
            >
              同时训练全局模型
            </Checkbox>
            {globalBusy && <span className="muted">全局模型训练中…</span>}
            {globalNote && <span className="muted">{globalNote}</span>}
          </div>
        )}

        {trainSource === "dataset" && datasetsError && (
          <Alert
            type="error"
            showIcon
            role="status"
            message={`读取数据集失败：${datasetsError}`}
            style={{ marginTop: 12 }}
            action={
              <Button size="small" onClick={() => goTo({ view: "datasets" })}>
                去数据集页
              </Button>
            }
          />
        )}
        {trainSource === "dataset" && !datasetsLoading && !datasetsError && datasets.length === 0 && (
          <Alert
            type="info"
            showIcon
            role="status"
            message="还没有导入任何公开数据集，先去「数据集」页导入吧。"
            style={{ marginTop: 12 }}
            action={
              <Button size="small" onClick={() => goTo({ view: "datasets" })}>
                前往数据集页
              </Button>
            }
          />
        )}


        <div className="algo-groups">
          {[
            { title: "经典机器学习", items: classicAlgorithms },
            { title: "深度学习", items: deepAlgorithms },
          ].map((group) => (
            <div className="algo-group" key={group.title}>
              <div className="algo-group-title">{group.title}</div>
              {group.items.map((algorithm) => {
                const checked = selected.includes(algorithm.key);
                return (
                  <div className={`algo-card${checked ? " is-checked" : ""}`} key={algorithm.key}>
                    <label className="algo-head">
                      <Checkbox
                        checked={checked}
                        onChange={(event) => toggleAlgorithm(algorithm.key, event.target.checked)}
                      >
                        {algorithm.name}
                      </Checkbox>
                      <span className="algo-desc">{algorithm.description}</span>
                    </label>
                    {checked && algorithm.params.length > 0 && (
                      <div className="algo-params">
                        {algorithm.params.map((param) => {
                          const key = `${algorithm.key}.${param.key}`;
                          return (
                            <label className="algo-param" key={param.key}>
                              <span className="algo-param-label">{param.label}</span>
                              <ParamInput
                                meta={param}
                                value={params[algorithm.key]?.[param.key] ?? param.default}
                                invalid={paramsInvalid.has(key)}
                                onChange={(next) => setParamValue(algorithm.key, param.key, next)}
                              />
                            </label>
                          );
                        })}
                      </div>
                    )}
                    {checked && algorithm.params.length === 0 && (
                      <p className="muted algo-noparam">该算法无可用超参数</p>
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        <div className="cleaning-actions">
          <Button
            type="primary"
            loading={submitting || datasetTraining}
            disabled={!canSubmit}
            onClick={() => void handleTrain()}
          >
            开始训练
          </Button>
          <Button
            className="soft-button"
            loading={comparisonStarting || comparisonId !== null}
            disabled={
              trainSource === "dataset" || !canSubmit || comparisonStarting || comparisonId !== null
            }
            onClick={() => void handleCompare()}
          >
            对比两类特征集
          </Button>
          <span className="muted">
            {(trainSource === "dataset" ? datasetId === null : repositoryId === null)
              ? trainSource === "dataset"
                ? "请先选择一个数据集"
                : "请先选择仓库"
              : selected.length === 0
                ? "请至少勾选一个算法"
                : paramsInvalid.size > 0
                  ? "有参数取值不合法，请先修正"
                  : ratioInvalid
                    ? "训练集比例超出允许区间"
                    : `将训练 ${selected.length} 个模型`}
          </span>
        </div>

        {error && <Alert type="error" showIcon message={error} style={{ marginTop: 12 }} />}
        {datasetError && (
          <Alert type="error" showIcon message={datasetError} style={{ marginTop: 12 }} />
        )}
      </Card>

      {batch && (
        <Card
          title="训练进度与结果"
          className="panel-card"
          extra={statusTag(batch.status)}
        >
          {batch.message && (
            <Alert
              type={batch.status === "FAILED" ? "error" : "info"}
              showIcon
              message={batch.message}
              style={{ marginBottom: 12 }}
            />
          )}

          {batch.config.scope === "dataset" && (
            <p className="label-source-summary" data-testid="batch-dataset-training">
              训练来源：公开数据集
              {datasets.find((dataset) => dataset.id === batch.config.dataset_id)?.name ??
                (batch.config.dataset_id != null
                  ? ` #${batch.config.dataset_id}`
                  : "")}
              ，产物登记为跨仓库模型，可在预测页用于任意仓库。
            </p>
          )}

          {pollStopped && pollStopped !== "finished" && (
            <Alert
              type="warning"
              showIcon
              message={`已停止读取进度：${pollStopped}`}
              style={{ marginBottom: 12 }}
            />
          )}

          {pollWarning && !pollStopped && (
            <Alert
              type="info"
              showIcon
              message={`连接不稳定，正在自动重试：${pollWarning}`}
              style={{ marginBottom: 12 }}
            />
          )}

          {batch.models.length === 0 ? (
            <StateHint kind="loading" message="训练已排队，正在等待 worker 执行…" />
          ) : (
            <Table<TrainingModelState>
              rowKey="key"
              size="small"
              dataSource={orderedBatchModels}
              columns={columns}
              pagination={false}
              expandable={{
                expandedRowRender: (row) => (
                  <EpochChart
                    history={row.history}
                    label={modelDisplayName({ name: row.name, model_type: row.key })}
                  />
                ),
              }}
            />
          )}

        </Card>
      )}

      {(comparison || comparisonStarting || comparisonError) && (
        <Card
          title="两类特征集对比"
          className="panel-card"
          extra={<Tag color="purple">同切分 · 同模型</Tag>}
        >
          {comparisonError && (
            <Alert
              type="error"
              showIcon
              message={comparisonError}
              style={{ marginBottom: 12 }}
            />
          )}
          {comparisonStarting || comparisonPairs.length === 0 ? (
            <StateHint kind="loading" message="对比训练已排队，正在等待两侧完成…" />
          ) : (
            <>
              <div className="comparison-toolbar">
                <span className="filter-label">对比指标</span>
                <Segmented
                  size="small"
                  value={comparisonMetric}
                  onChange={(value) => setComparisonMetric(value as ComparisonMetricKey)}
                  options={COMPARISON_METRICS.map((item) => ({
                    label: item.label,
                    value: item.key,
                  }))}
                />
                <span className="muted">变化 = 专家 + 语义 − 仅专家特征</span>
              </div>
              <div className="comparison-summary">
                <div className="comparison-stat">
                  <span>语义提升模型</span>
                  <strong>
                    {comparisonSummary.improved} / {comparisonSummary.total}
                  </strong>
                </div>
                <div className="comparison-stat">
                  <span>平均仅专家</span>
                  <strong>{metricText(comparisonSummary.averageExpert)}</strong>
                </div>
                <div className="comparison-stat">
                  <span>平均专家 + 语义</span>
                  <strong>{metricText(comparisonSummary.averageSemantic)}</strong>
                </div>
                <div className="comparison-stat">
                  <span>最佳语义模型</span>
                  <strong>
                    {comparisonSummary.best
                      ? `${comparisonSummary.best.pair.label} · ${metricText(comparisonSummary.best.value)}`
                      : "—"}
                  </strong>
                </div>
              </div>
              <Table<ComparisonPair>
                rowKey="key"
                size="small"
                dataSource={comparisonPairs}
                columns={comparisonColumns}
                pagination={false}
                scroll={{ x: 850 }}
              />
            </>
          )}
        </Card>
      )}

      {hasCompletedModel && (
        <WorkflowNext
          step="03 · 模型构建"
          title={hasActiveModel ? "默认模型已就绪，开始风险审查" : "训练完成，先比较并设置默认模型"}
          description={
            hasActiveModel
              ? "当前默认模型已就绪，风险列表会优先展示最近一次预测使用的模型；也可以先去模型管理比较同批训练的其他算法。"
              : "训练结果已经落库。到模型管理比较 AUC、F1、Recall@20%LOC 与 Popt，并把最适合的模型设为默认。"
          }
          actions={
            hasActiveModel ? (
              <>
                <Button type="primary" onClick={() => goTo({ view: "risks" })}>
                  查看风险提交
                </Button>
                <Button className="soft-button" onClick={() => goTo({ view: "models" })}>
                  比较全部模型
                </Button>
              </>
            ) : (
              <Button type="primary" onClick={() => goTo({ view: "models" })}>
                去模型管理
              </Button>
            )
          }
        />
      )}
    </PageFrame>
  );
}
