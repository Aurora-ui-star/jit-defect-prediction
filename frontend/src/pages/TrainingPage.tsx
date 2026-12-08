import {
  Alert,
  Button,
  Card,
  Checkbox,
  InputNumber,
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
import type { FeatureSet } from "../api/samples";
import {
  fetchAlgorithms,
  fetchTrainingBatch,
  startTraining,
  trainDatasetModel,
  trainGlobalModel,
} from "../api/training";
import type {
  AlgorithmMeta,
  ParamMeta,
  SelectionMetric,
  TrainingBatch,
  TrainingModelState,
} from "../api/training";
import { EpochChart } from "../components/charts/EpochChart";
import { LabelWithTip } from "../components/HelpTip";
import { PageFrame } from "../components/console/PageFrame";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import { StateHint } from "../components/StateHint";
import { usePersistedSetting } from "../hooks/usePersistedSetting";
import { buildDemoTrainingBatch } from "../demo/mockConsoleData";
import { modelOrderIndex } from "../utils/modelOrder";
import { modelDisplayName } from "../utils/modelTable";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import { notifyDataChanged } from "../hooks/useAutoRefresh";
import { FEATURE_SET_LABELS, featureSetChoicesFor } from "../utils/featureSet";
import type { FeatureSetChoice } from "../utils/featureSet";
import { paramHelp } from "../utils/paramHelp";
import { SplitTable } from "../components/SplitTable";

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

/**
 * 三种训练来源。
 *
 * `global` 是新增的一项：用**多个仓库**的样本合并训练一个跨仓库模型，
 * 与「单仓库训练」「公开数据集训练」并列。选样本来源时只列仓库，
 * 不列公开数据集——数据集训练有自己的入口，混在这里会让「样本从哪来」变得说不清。
 */
type TrainSource = "repo" | "global" | "dataset";

const SOURCE_OPTIONS: { value: TrainSource; label: string; hint: string }[] = [
  { value: "repo", label: "仓库训练", hint: "用一个仓库的样本训练，模型只服务这个仓库" },
  {
    value: "global",
    label: "全局模型训练",
    hint: "选多个仓库合并样本，训练跨仓库兜底模型",
  },
  {
    value: "dataset",
    label: "公开数据集训练",
    hint: "用已导入的公开数据集训练，产物可给任意仓库用",
  },
];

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
      {invalid && meta.min !== null && meta.max !== null && (
        <span className="algo-param-range field-error">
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
 * 数据切分说明。
 *
 * 「训练用哪些、测试用哪些」是训练页最容易被误解的一处：用户会以为系统随机挑了两堆提交。
 * 实际做法是**按提交时间从早到晚排序后切一刀**——前 80% 当训练集，后 20% 当测试集。
 * 这么做是为了模拟真实场景：用历史数据学规律，去预测「还没发生的提交」。
 */
function SplitSummary({
  split,
  ratio,
}: {
  split: { train_samples: number; test_samples: number };
  ratio: number | null;
}) {
  const total = split.train_samples + split.test_samples;
  const trainPercent = total === 0 ? 0 : (split.train_samples / total) * 100;

  return (
    <div className="result-section">
      <div className="result-section-head">
        <h3 className="result-section-title">
          <LabelWithTip label="数据切分" title="训练集与测试集是怎么分的">
            <p>
              把该样本来源下<strong>所有已标注样本按提交时间从早到晚排序</strong>，然后在
              {ratio === null ? "设定" : ` ${(ratio * 100).toFixed(0)}% `}
              的位置切一刀：
            </p>
            <ul>
              <li>
                <strong>训练集</strong>：切口之前的提交，比较早，模型从这些样本学规律；
              </li>
              <li>
                <strong>测试集</strong>：切口之后的提交，比较新，模型训练时完全没看过，
                只用来检验对没见过的提交判得准不准。
              </li>
            </ul>
            <p>
              按时间切而不用随机切，是因为真实场景就是用过去的数据预测将来的提交。
              随机切会让模型提前见过未来，指标虚高。
            </p>
          </LabelWithTip>
        </h3>
        <span className="result-section-meta">
          共 {total} 条 · 训练 {split.train_samples} · 测试 {split.test_samples}
        </span>
      </div>
      <div className="split-bar" role="img" aria-label="训练集与测试集比例">
        <span className="split-bar-train" style={{ width: `${trainPercent}%` }}>
          训练 {split.train_samples}
        </span>
        <span className="split-bar-test" style={{ width: `${100 - trainPercent}%` }}>
          测试 {split.test_samples}
        </span>
      </div>
    </div>
  );
}

/**
 * 训练页（九宫格 ④）。
 *
 * 算法勾选与参数表单**完全由 `GET /algorithms` 驱动**——后端新增算法或参数时，
 * 这里一行都不用改。硬编码算法名会让「算法库」这一格看起来是写死的页面，
 * 而不是可扩展的平台。
 */
export function TrainingPage() {
  // 与数据集页共用同一份「当前仓库」，切页面不必重选
  const consoleState = useConsoleState();
  const repositoryId = consoleState.repo;
  const { items: repositories } = useRepositories();

  const [algorithms, setAlgorithms] = useState<AlgorithmMeta[]>([]);
  /**
   * 被勾选的算法。
   *
   * 默认**一个都不选**：过去默认全选 8 个，用户点「开始训练」时往往没意识到
   * 自己要等 8 个模型跑完（深度模型尤其慢）。空选之后必须先做一次选择，
   * 训练开销变成用户明确决定的结果。
   */
  const [selected, setSelected] = useState<string[]>([]);
  const [params, setParams] = useState<Record<string, Record<string, number | string | boolean>>>(
    {},
  );
  const [trainRatio, setTrainRatio] = usePersistedSetting<number>(
    "training.train_ratio",
    0.8,
  );
  /** 最优模型口径：AUC（默认，整体排序）或 Popt（有限审查预算下的收益）。 */
  const [selectionMetric, setSelectionMetric] = usePersistedSetting<SelectionMetric>(
    "training.selection_metric",
    "auc",
  );
  /** 训练来源；默认仓库训练，与最常用的路径一致。 */
  const [trainSource, setTrainSource] = useState<TrainSource>("repo");
  /**
   * 特征集：只能在「接入这个仓库时勾选的那几档」之间切换。
   *
   * 不让用户切到范围外的口径：同一个仓库用没勾过的特征训练，模型就和这个仓库
   * 的其他模型对不上，跨算法比较也失去意义。想用别的口径，接入一个新仓库并勾它。
   *
   * 勾了多档时这里可以切换，正是为了做消融对比：同一批样本、同一个切分，
   * 只有特征不同，差异才说明是特征带来的。
   */
  const currentRepository = repositories.find((item) => item.id === repositoryId) ?? null;
  const featureSetChoices = featureSetChoicesFor(currentRepository?.feature_sets);
  const allowedFeatureSets = featureSetChoices.map((choice) => choice.value);
  const featureSet = (
    allowedFeatureSets.includes(consoleState.featureSet as FeatureSetChoice)
      ? consoleState.featureSet
      : (allowedFeatureSets[0] ?? "kamei14")
  ) as FeatureSetChoice;
  /** 全局训练选中的仓库（多选）。 */
  const [globalRepoIds, setGlobalRepoIds] = useState<number[]>([]);

  const [batch, setBatch] = useState<TrainingBatch | null>(null);
  const [lastBatches, setLastBatches] = usePersistedSetting<Record<string, string>>(
    "training.last_batches",
    {},
  );
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [pollStopped, setPollStopped] = useState<string | null>(null);
  const [pollWarning, setPollWarning] = useState<string | null>(null);
  /** 全局训练是同步接口，结束后单独记一条结果说明。 */
  const [globalResult, setGlobalResult] = useState<string | null>(null);

  // 公开数据集训练：选一个数据集即可脱离仓库训练（自带 14 维特征与标签）
  const [datasetId, setDatasetId] = useState<number | null>(null);
  const [datasetTraining, setDatasetTraining] = useState(false);
  const [datasetError, setDatasetError] = useState<string | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(true);
  const [datasetsError, setDatasetsError] = useState<string | null>(null);

  const failuresRef = useRef(0);
  // 轮询令牌：开始新训练或切换仓库时 +1，用来丢弃上一批次的迟到响应
  const pollTokenRef = useRef(0);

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

  // 算法清单：只把参数默认值填好，**不默认勾选**
  useEffect(() => {
    fetchAlgorithms()
      .then((data) => {
        setAlgorithms(data.algorithms);
        const defaults: Record<string, Record<string, number | string | boolean>> = {};
        for (const algorithm of data.algorithms) {
          defaults[algorithm.key] = Object.fromEntries(
            algorithm.params.map((param) => [param.key, param.default]),
          );
        }
        setParams(defaults);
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

  /** 样本来源是否已选定：三个来源各有各的前置条件。 */
  const sourceReady =
    trainSource === "dataset"
      ? datasetId !== null
      : trainSource === "global"
        ? globalRepoIds.length > 0
        : repositoryId !== null;

  const canSubmit = sourceReady && selected.length > 0 && !ratioInvalid && paramsInvalid.size === 0;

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

  /** 轮询批次进度；进入终态后停止，读取失败只降速重试、不再让页面假死。 */
  const poll = useCallback(async (batchId: string, token: number) => {
    if (token !== pollTokenRef.current) return;
    try {
      const data = await fetchTrainingBatch(batchId);
      if (token !== pollTokenRef.current) return;
      failuresRef.current = 0;
      setPollWarning(null);
      setBatch(data);
      if (data.status === "DONE" || data.status === "FAILED") {
        setPollStopped("finished");
        // 训练完成后模型清单/评估指标都变了，通知其它页面自动刷新
        notifyDataChanged();
      }
    } catch (cause) {
      failuresRef.current += 1;
      if (failuresRef.current >= MAX_POLL_FAILURES) {
        setPollWarning(asApiError(cause).message || "读取训练进度失败");
      }
    }
  }, []);

  // 轮询：只在「已发起且未终态」时启动；连接不稳时自动降速继续重试
  useEffect(() => {
    if (!batch || pollStopped) return;
    const batchId = batch.batch_id;
    const delay = pollWarning ? SLOW_POLL_INTERVAL_MS : POLL_INTERVAL_MS;
    const token = pollTokenRef.current + 1;
    pollTokenRef.current = token;
    const timer = window.setInterval(() => {
      void poll(batchId, token);
    }, delay);
    return () => window.clearInterval(timer);
  }, [batch, pollStopped, poll, pollWarning]);

  // 切走页面后组件会卸载；回来时按仓库恢复最近一次训练批次，
  // 否则训练结果看起来“消失了”，只能靠重复训练重新生成。
  useEffect(() => {
    if (submitting || datasetTraining) return;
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
  }, [repositoryId, batch, lastBatches, submitting, datasetTraining]);

  const handleTrain = async () => {
    if (!canSubmit) return;
    if (trainSource === "dataset") {
      await handleDatasetTrain();
      return;
    }
    if (trainSource === "global") {
      await handleGlobalTrain();
      return;
    }
    if (repositoryId === null) return;
    setSubmitting(true);
    setError(null);
    setPollStopped(null);
    setBatch(null);
    pollTokenRef.current += 1;
    failuresRef.current = 0;
    try {
      if (consoleState.demo) {
        setBatch(
          buildDemoTrainingBatch({
            repositoryId,
            featureSet: featureSet as FeatureSet,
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
        feature_set: featureSet as FeatureSet,
        models: selected,
        train_ratio: trainRatio,
        hyperparams,
        selection_metric: selectionMetric,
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
          feature_set: featureSet as FeatureSet,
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

  /**
   * 全局模型训练：把选中的多个仓库样本合起来训练一个跨仓库模型。
   *
   * 接口是同步的（一次返回训练好的模型），因此没有批次可轮询；
   * 训练完成后把结果拼成一条只读的「结果」展示，保持与仓库训练同样的信息密度。
   */
  const handleGlobalTrain = async () => {
    setSubmitting(true);
    setError(null);
    setGlobalResult(null);
    try {
      const hyperparams = Object.fromEntries(
        selected.map((key) => [key, params[key] ?? {}]),
      );
      const model = await trainGlobalModel({
        feature_set: featureSet,
        models: selected,
        train_ratio: trainRatio,
        // 多仓库样本来源：后端目前取全库样本，`repository_ids` 待后端支持
        repository_ids: globalRepoIds,
        hyperparams,
        selection_metric: selectionMetric,
      });
      setGlobalResult(
        // 不再拼 AUC：训练不产出指标，硬拼出来只会是「AUC —」，
        // 用户会以为训练失败。指标要他去评估页确认。
        `全局模型已训练完成：${model.name} · ${
          FEATURE_SET_LABELS[model.feature_set] ?? model.feature_set
        }。到模型评估页确认指标。`,
      );
      notifyDataChanged();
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
    setBatch(null);
    pollTokenRef.current += 1;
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

  const columns = useMemo<ColumnsType<TrainingModelState>>(
    () => [
      {
        title: "模型",
        dataIndex: "name",
        // 给宽度并左对齐：不给宽度时这一列会吃掉整张表的剩余空间，
        // 模型名后面拖出一条几百像素的空白，状态和评估被推到最右边，
        // 一行里要横跨半屏才读得完。
        // 220px 刚好装下「Transformer · 543ae6」这类最长的名字。
        width: 220,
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
      {
        // 指标不放这里：训练只产出模型，评估是评估页上的一次显式动作。
        // 这一列只说明「评没评过」，把指标数搬到本页会让用户误以为
        // 训练完就已经有结论了。
        title: "评估",
        key: "evaluated",
        width: 120,
        align: "center" as const,
        render: (_: unknown, row: TrainingModelState) => {
          if (row.status !== "DONE") return <span className="muted">—</span>;
          if (!row.evaluated) return <Tag>未评估</Tag>;
          return <Tag color="green">已评估</Tag>;
        },
      },
      {
        // 空列吸收剩余宽度。三列都定宽后总宽小于容器，剩余空间会被平均分给
        // 各列，模型列又被撑开；留一列没有宽度的占位列，余量全落在它身上，
        // 前三列就能保持固定宽度。
        title: "",
        key: "spacer",
        render: () => null,
      },
    ],
    [],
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
  /** 训练完成但还没到评估页确认过的模型数；为 0 时不额外提一句 */
  const pendingEvaluation =
    batch?.models.filter((model) => model.status === "DONE" && !model.evaluated).length ?? 0;

  return (
    <PageFrame eyebrow="模型与评估" title="模型训练">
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

      <Card className="panel-card" title="训练配置">
        {/* 训练来源：三种并列，各自说清「样本从哪来」 */}
        <div className="training-source-switch">
          {SOURCE_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              aria-pressed={trainSource === option.value}
              className={`training-source-option${trainSource === option.value ? " is-active" : ""}`}
              title={option.hint}
              onClick={() => {
                setTrainSource(option.value);
                setBatch(null);
                setPollStopped(null);
                setGlobalResult(null);
              }}
            >
              {option.label}
            </button>
          ))}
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
          ) : trainSource === "global" ? (
            <div className="ui-field">
              <span className="ui-field-label">
                <LabelWithTip label="样本来源（可多选仓库）" title="全局模型的样本怎么选">
                  <p>勾选哪些仓库，就把这些仓库的<strong>已标注样本合并</strong>起来训练。</p>
                  <p>
                    至少要选一个。选得越多，模型见过的代码风格越丰富，训练也越慢，
                    建议选 2 到 4 个规模相近的仓库。
                  </p>
                  <p>公开数据集不在这里选，数据集训练有单独的入口。</p>
                </LabelWithTip>
              </span>
              <Select
                mode="multiple"
                aria-label="选择样本来源仓库"
                style={{ width: "100%" }}
                placeholder="选择参与训练的仓库（可多选）"
                value={globalRepoIds}
                onChange={(values) => setGlobalRepoIds(values)}
                optionFilterProp="label"
                options={repositories.map((repo) => ({
                  value: repo.id,
                  label: formatRepositoryLabel(repo),
                }))}
              />
            </div>
          ) : (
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
          )}

          {/* 特征集只读：接入仓库时就定下了，这里只负责显示。
              公开数据集模式固定自带 14 维，与仓库的特征集无关。 */}
          <div className="ui-field">
            <span className="ui-field-label">
              <LabelWithTip label="特征集" title="这个仓库用什么特征训练">
                {trainSource === "dataset" ? (
                  <p>公开数据集自带 14 维特征，口径固定。</p>
                ) : (
                  <>
                    <p>
                      选项范围由接入这个仓库时勾选的特征集决定，这里只能在勾过的几档之间切换。
                    </p>
                    <p>
                      勾了多档就能在同一批样本上做消融对比：训练集切分相同、模型相同，
                      只有特征不同，差异才说明是特征带来的。
                    </p>
                    <p>
                      想用勾选范围外的口径，请接入一个新仓库并在接入时勾上它。
                    </p>
                  </>
                )}
              </LabelWithTip>
            </span>
            <Select
              aria-label="特征集"
              style={{ width: "100%" }}
              // 只有一档时禁用（点开也只有一个选项，不如直接灰掉）；
              // 多档时可选，但选项已限定在接入时勾选的范围里
              disabled={trainSource !== "dataset" && featureSetChoices.length <= 1}
              value={trainSource === "dataset" ? DATASET_FEATURE_SET : featureSet}
              onChange={(value) => setConsoleState({ featureSet: value as FeatureSet })}
              options={
                trainSource === "dataset"
                  ? [{ value: DATASET_FEATURE_SET, label: FEATURE_SET_LABELS[DATASET_FEATURE_SET] }]
                  : featureSetChoices
              }
            />
          </div>

          <div className="ui-field">
            <span className="ui-field-label">
              <LabelWithTip label="训练集比例" title="这个比例决定什么">
                <p>
                  按提交时间排序后，取前多少比例的提交当<strong>训练集</strong>，剩下的当
                  <strong>测试集</strong>。
                </p>
                <p>
                  0.8 表示前 80% 用来训练、后 20% 用来检验。调高会留更少数据做检验，
                  指标更容易偏高但不稳；允许范围 0.5 ~ 0.9。
                </p>
              </LabelWithTip>
            </span>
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
            {ratioInvalid && (
              <span className="field-error">
                允许 {TRAIN_RATIO_MIN} ~ {TRAIN_RATIO_MAX}
              </span>
            )}
          </div>

          <div className="ui-field">
            <span className="ui-field-label">
              <LabelWithTip label="最优模型口径" title="训完之后按什么选生效模型">
                <p>
                  <strong>AUC</strong>：看整体排序能力，适合「按概率排序」的常规审查。
                </p>
                <p>
                  <strong>Popt</strong>：看有限审查预算下的收益，适合「只审一部分改动」的
                  场景；与风险列表的「审查效率降序」配合使用。
                </p>
                <p>只影响「哪个模型被设为生效」，不改各模型已算出的指标。</p>
              </LabelWithTip>
            </span>
            <Select
              aria-label="最优模型口径"
              style={{ width: "100%" }}
              disabled={trainSource === "dataset"}
              value={selectionMetric}
              onChange={(value) => setSelectionMetric(value as SelectionMetric)}
              options={[
                { value: "auc", label: "AUC（整体排序）" },
                { value: "popt", label: "Popt（审查预算收益）" },
              ]}
            />
            {trainSource === "dataset" && (
              <span className="ui-field-hint">数据集训练的选优口径固定为 AUC</span>
            )}
          </div>
        </div>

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
                    </label>
                    {checked && algorithm.params.length > 0 && (
                      <div className="algo-params">
                        {algorithm.params.map((param) => {
                          const key = `${algorithm.key}.${param.key}`;
                          const help = paramHelp(param.key);
                          return (
                            <div className="algo-param" key={param.key}>
                              <span className="algo-param-label">
                                <LabelWithTip
                                  label={param.label}
                                  title={`${param.label}（${param.key}）`}
                                >
                                  <p>{help.what}。</p>
                                  <p>{help.effect}</p>
                                  {param.min !== null && param.max !== null && (
                                    <p>
                                      允许取值 <strong>{param.min}</strong> ~ <strong>{param.max}</strong>
                                      ，默认 {String(param.default)}。
                                    </p>
                                  )}
                                </LabelWithTip>
                              </span>
                              <ParamInput
                                meta={param}
                                value={params[algorithm.key]?.[param.key] ?? param.default}
                                invalid={paramsInvalid.has(key)}
                                onChange={(next) => setParamValue(algorithm.key, param.key, next)}
                              />
                            </div>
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
          <span className="muted">
            {!sourceReady
              ? trainSource === "dataset"
                ? "请先选择一个数据集"
                : trainSource === "global"
                  ? "请先勾选至少一个样本来源仓库"
                  : "请先选择仓库"
              : selected.length === 0
                ? `请至少勾选一个算法（当前 0/${algorithms.length}）`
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
        {globalResult && (
          <Alert type="success" showIcon message={globalResult} style={{ marginTop: 12 }} />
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

          {/* 第 18 项：把「哪些数据成了训练集/测试集」摆在结果最前面。
              仓库训练时给出逐条明细表（能看出哪些提交进了训练、哪些没进）；
              数据集训练没有仓库可查样本，退回原来的比例条。 */}
          {batch.split &&
            (batch.repository_id === null ? (
              <SplitSummary split={batch.split} ratio={batch.config.train_ratio ?? null} />
            ) : (
              <SplitTable
                repositoryId={batch.repository_id}
                featureSet={(batch.config.feature_set ?? "kamei14") as FeatureSet}
                trainSamples={batch.split.train_samples}
                testSamples={batch.split.test_samples}
                ratio={batch.config.train_ratio ?? null}
              />
            ))}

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
            <div className="result-section">
              <div className="result-section-head">
                <h3 className="result-section-title">模型结果</h3>
              </div>
              <StateHint kind="loading" message="训练已排队，正在等待 worker 执行…" />
            </div>
          ) : (
            <div className="result-section">
              <div className="result-section-head">
                <h3 className="result-section-title">模型结果</h3>
                <span className="result-section-meta">
                  {batch.models.length} 个模型
                  {pendingEvaluation > 0 && ` · ${pendingEvaluation} 个待评估`}
                </span>
              </div>
              <Table<TrainingModelState>
                rowKey="key"
                size="small"
                className="result-table"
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
            </div>
          )}
        </Card>
      )}

      {hasCompletedModel && (
        <WorkflowNext
          step="03 · 模型构建"
          title={hasActiveModel ? "生效模型已就绪，开始风险审查" : "训练完成，可比较同批模型"}
          description={
            hasActiveModel
              ? "风险列表会优先展示最近一次预测使用的模型；也可以先去模型评估比较同批训练的其他算法。"
              : "训练结果已经落库。到模型评估比较 AUC、F1 与 Popt。"
          }
          actions={
            hasActiveModel ? (
              <>
                <Button type="primary" onClick={() => goTo({ view: "risks" })}>
                  查看风险提交
                </Button>
                <Button className="soft-button" onClick={() => goTo({ view: "evaluation" })}>
                  去模型评估
                </Button>
              </>
            ) : (
              <Button type="primary" onClick={() => goTo({ view: "evaluation" })}>
                去模型评估
              </Button>
            )
          }
        />
      )}
    </PageFrame>
  );
}
