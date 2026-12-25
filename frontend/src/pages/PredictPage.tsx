import { Alert, Button, Modal, Select, Switch, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { fetchModels } from "../api/models";
import { runPrediction, runPredictionFromCsv } from "../api/predictions";
import type {
  PredictionRunResult,
  PredictionUploadResult,
  PredictionUploadRow,
} from "../api/predictions";
import { fetchRepositories } from "../api/repositories";
import type { ModelScope, Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { HelpTip, LabelWithTip } from "../components/HelpTip";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
} from "../utils/repositoryLabel";
import { featureSetLabel } from "../utils/featureSet";
import { latestIdsByTarget } from "../utils/modelBatch";
import { modelDisplayName } from "../utils/modelTable";
import { previewLocalCsv } from "../utils/csvPreview";
import type { CsvPreview } from "../utils/csvPreview";
import { notifyDataChanged } from "../hooks/useAutoRefresh";
import { RISK_LABELS } from "../utils/risk";
import { DemoPredictPage } from "./DemoPredictPage";

type ModelRow = Awaited<ReturnType<typeof fetchModels>>["items"][number];

/** 预测页的模型来源筛选：仓库 / 全局 / 数据集 / 跨仓库。 */
type SourceKind = "repo" | "global" | "dataset";

/**
 * 模型来源的三档。抽成常量而不是写在组件里：
 * 判定「当前来源是否有效」要用它，而那时组件内的选项数组还没初始化。
 */
const SOURCE_CHOICES: { value: SourceKind; label: string }[] = [
  { value: "repo", label: "仓库模型" },
  { value: "global", label: "全局模型" },
  { value: "dataset", label: "数据集模型" },
];

/**
 * 预测的数据来源。
 *
 * 三种来源对应三种真实处境：
 * - `repo`：仓库已经解析完、特征算好了，直接打分（最常见）；
 * - `unlabeled`：仓库还没打标签，但特征齐了也能预测——这正是评审员在
 *   「还没人工确认过缺陷」的代码上最需要的场景；
 * - `csv`：样本还在自己手里（一份提交清单），没入库。
 */
type DataSource = "repo" | "unlabeled" | "csv";

function scopeOfModel(model: ModelRow, repositoryId: number | null): ModelScope {
  // 后端返回的 scope 是模型自身的归属，不是「相对当前目标仓库」的关系：
  // 别仓库训练的模型自身 scope 也是 repo，这里必须按目标仓库重新判定。
  if (model.repository_id == null) {
    return model.scope === "dataset" ? "dataset" : "global";
  }
  return model.repository_id === repositoryId ? "repo" : "cross";
}

/**
 * 模型是「在哪份数据上训出来的」。
 *
 * 用来分组算「最近一批」：预测页的仓库模型下拉把本仓库和别的仓库的模型放在
 * 同一组里，若只按全局最新一批筛，别的仓库刚训完就会把当前仓库的模型全藏起来。
 * 按训练目标分开算，每个仓库/数据集各自保留自己最新的一批。
 */
function trainingTargetOf(model: ModelRow): string {
  if (model.repository_id != null) return `repo:${model.repository_id}`;
  if (model.scope === "dataset") return `dataset:${model.dataset_key ?? ""}`;
  return "global";
}

/** 本仓库模型之外的选择都提示「可能变差」，避免误用导致指标下降。 */
function needsConfirm(scope: ModelScope): boolean {
  return scope === "cross" || scope === "dataset";
}

function scopeLabel(scope: ModelScope | undefined): string {
  if (scope === "global") return "全局模型";
  if (scope === "dataset") return "数据集模型";
  if (scope === "cross") return "跨仓库模型";
  return "本仓库模型";
}

/**
 * 仓库是否归入当前数据来源。
 *
 * - `unlabeled`：已解析但还没有任何缺陷标签（`labeled_commits === 0`）；
 *   字段缺失的老响应无法确认，视为不符合。
 * - `repo`：已有缺陷标签（`labeled_commits > 0`）；字段缺失时按已标注处理，
 *   保持对老响应与旧测试数据的兼容。
 */
function matchesDataSource(repo: Repository, source: DataSource): boolean {
  if (source === "unlabeled") return repo.labeled_commits === 0;
  if (source === "repo") return (repo.labeled_commits ?? 1) > 0;
  return true;
}

export function PredictPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoPredictPage />;
  return <PredictPageInner />;
}

function PredictPageInner() {
  const { repo, model } = useConsoleState();
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [models, setModels] = useState<ModelRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PredictionRunResult | null>(null);
  const [sourceKind, setSourceKind] = useState<SourceKind>("repo");
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetKey, setDatasetKey] = useState<string | null>(null);
  /**
   * 模型下拉默认只列最近一批训练的模型。
   * 换模型对比时经常要翻更早的那批，所以留一个开关，而不是彻底不给看。
   */
  const [showHistory, setShowHistory] = useState(false);

  /** 数据来源：默认用已有仓库。 */
  const [dataSource, setDataSource] = useState<DataSource>("repo");
  /** CSV 预测：文件与其预览、以及逐行结果。 */
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<CsvPreview | null>(null);
  const [csvError, setCsvError] = useState<string | null>(null);
  const [csvRows, setCsvRows] = useState<PredictionUploadRow[] | null>(null);
  /** CSV 预测的汇总结果（含 predicted / skipped / high_risk），用于展示识别情况 */
  const [csvResult, setCsvResult] = useState<PredictionUploadResult | null>(null);

  const loadRepositories = useCallback(async () => {
    try {
      const page = await fetchRepositories(1, 100);
      setRepositories(page.items);
    } catch (cause) {
      setError(asApiError(cause).message);
    }
  }, []);

  useEffect(() => {
    void loadRepositories();
  }, [loadRepositories]);

  const loadModels = useCallback(async () => {
    try {
      const data = await fetchModels();
      setModels(data.items);
    } catch (cause) {
      setError(asApiError(cause).message);
    }
  }, []);

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  useEffect(() => {
    fetchDatasets()
      .then((data) => {
        setDatasets(data.items);
        setDatasetKey((current) => current ?? data.items[0]?.dataset_key ?? null);
      })
      .catch(() => setDatasets([]));
  }, []);

  /**
   * 当前来源必须落在选项内。
   *
   * 来源分类调整过（曾经有独立的「跨仓库」一档），若状态里残留了已经被删掉的值，
   * 分组会一个都匹配不上，下拉框直接空掉且没有任何提示。这里兜底回第一档，
   * 保证无论状态从哪来，都至少有一个可选来源。
   */
  const activeSource: SourceKind = SOURCE_CHOICES.some(
    (option) => option.value === sourceKind,
  )
    ? sourceKind
    : SOURCE_CHOICES[0].value;

  /**
   * 当前来源下的全部候选模型，含更早批次的。
   *
   * 「仓库模型」这一组把本仓库训的和别的仓库训的放在一起：两者的区别只是
   * 训练数据来自哪个仓库，对用户来说是同一件事（都是某个仓库的模型）。
   * 拆成两个并列按钮会出现「本仓库模型」空空如也、「跨仓库」里塞满别人模型的局面，
   * 一个空标签页比多一个按钮更难理解。
   *
   * 别人的模型在标签里带上来源仓库名，用起来仍然能分辨。
   * 本仓库的排在前面，因为它们的代码风格对得上，是首选。
   *
   * 排序规则：本仓库优先，同组内按训练时间从新到旧。
   * 不按名称排，有两个原因：名称排序受系统语言影响（中文按拼音、英文按码位），
   * 同一份代码在不同机器上顺序会不一样；而且按名称排的话，打开「显示历史模型」
   * 会把选中的模型悄悄换成另一条——时间从新到旧排就不会，新批次始终在最前。
   *
   * 先把「全部候选」算出来，再按最近一批过滤，是为了能报出「收起了几条」。
   */
  const allModelEntries = useMemo(() => {
    const entries: {
      bucket: SourceKind;
      target: string;
      id: number;
      label: string;
      own: boolean;
      trainedAt: string;
    }[] = [];
    for (const item of models) {
      const scope = scopeOfModel(item, repo);
      // 跨仓库的模型归到「仓库模型」组里
      const bucket: SourceKind = scope === "cross" ? "repo" : scope;
      if (bucket !== activeSource) continue;
      if (bucket === "dataset" && datasetKey !== null && item.dataset_key !== datasetKey)
        continue;
      const owner =
        bucket === "dataset"
          ? (item.dataset_key ?? "数据集")
          : scope === "cross"
            ? formatRepositoryLabelById(item.repository_id, repositories)
            : "本仓库";
      const suffix = bucket === "global" ? "全局兜底" : owner;
      entries.push({
        bucket,
        target: trainingTargetOf(item),
        id: item.id,
        label: `${modelDisplayName(item)} · ${suffix} · AUC ${
          item.auc === null ? "—" : item.auc.toFixed(3)
        }`,
        own: scope === "repo",
        trainedAt: item.trained_at ?? "",
      });
    }
    // 本仓库优先；同组内按训练时间从新到旧，最后用 id 兜底保证顺序稳定
    entries.sort((left, right) => {
      if (left.own !== right.own) return left.own ? -1 : 1;
      if (left.trainedAt !== right.trainedAt) return left.trainedAt < right.trainedAt ? 1 : -1;
      return right.id - left.id;
    });
    return entries;
  }, [models, repo, repositories, activeSource, datasetKey]);

  /** 每个训练目标最近一批的模型 id。切仓库后别的仓库新训的模型不会误伤本仓库。 */
  const latestIds = useMemo(() => latestIdsByTarget(models, trainingTargetOf), [models]);

  /**
   * 默认只留最近一批训练的模型，更早的收起来。
   *
   * 某个目标一条训练时间都没有时（很老的数据）不过滤，否则下拉会空成一片，
   * 让人以为模型丢了。
   */
  const visibleModelEntries = useMemo(() => {
    if (showHistory) return allModelEntries;
    return allModelEntries.filter((entry) => {
      const latest = latestIds.get(entry.target);
      if (!latest || latest.size === 0) return true;
      return latest.has(entry.id);
    });
  }, [allModelEntries, latestIds, showHistory]);

  /** 被收进历史的条数，用来说清「还有几条没显示」。 */
  const hiddenHistoryCount = allModelEntries.length - visibleModelEntries.length;

  const modelOptions = useMemo(() => {
    const groups: Record<string, { value: number; label: string }[]> = {
      repo: [],
      global: [],
      dataset: [],
    };
    for (const entry of visibleModelEntries) {
      groups[entry.bucket].push({ value: entry.id, label: entry.label });
    }
    const labels: Record<string, string> = {
      repo: "仓库模型",
      global: "全局模型",
      dataset: "数据集模型",
    };
    return (["repo", "global", "dataset"] as const)
      .filter((scope) => groups[scope].length > 0)
      .map((scope) => ({ label: labels[scope], options: groups[scope] }));
  }, [visibleModelEntries]);

  /** 当前来源下可选模型的扁平列表，默认取第一个。 */
  const availableModelIds = useMemo(
    () => modelOptions.flatMap((group) => group.options.map((item) => item.value)),
    [modelOptions],
  );

  const selectedModel = useMemo(() => {
    if (model !== null && availableModelIds.includes(model)) return model;
    return availableModelIds[0] ?? null;
  }, [model, availableModelIds]);

  const selectedModelMeta = useMemo(
    () => models.find((item) => item.id === selectedModel) ?? null,
    [models, selectedModel],
  );

  /** 来源只有三类：模型是某个仓库训的、全库合并训的、还是公开数据集训的。 */
  const sourceOptions = SOURCE_CHOICES;


  /** 切到数据集来源时，默认选一个有训练好的数据集，避免下拉空着。 */
  useEffect(() => {
    if (sourceKind !== "dataset") return;
    const keys = models
      .filter((item) => item.scope === "dataset" && item.dataset_key)
      .sort((left, right) => right.id - left.id)
      .map((item) => item.dataset_key as string);
    if (keys.length === 0) return;
    if (datasetKey === null || !keys.includes(datasetKey)) {
      setDatasetKey(keys[0]);
    }
  }, [sourceKind, models, datasetKey]);

  /** 目标仓库没有自有模型时，默认退到全局模型。 */
  useEffect(() => {
    if (repo === null || models.length === 0) return;
    const hasRepoModel = models.some((item) => scopeOfModel(item, repo) === "repo");
    if (!hasRepoModel) {
      setSourceKind((current) => (current === "repo" ? "global" : current));
    }
  }, [models, repo]);

  // 切换目标仓库时清空上一次的模型选择，避免沿用别的仓库或旧批次的模型
  const lastRepoRef = useRef<number | null>(repo);
  useEffect(() => {
    if (lastRepoRef.current === repo) return;
    lastRepoRef.current = repo;
    if (model !== null) setConsoleState({ model: null });
  }, [repo, model]);

  const pickModel = (value: number) => {
    const picked = models.find((item) => item.id === value);
    if (!picked) return;
    const scope = scopeOfModel(picked, repo);
    if (!needsConfirm(scope)) {
      setConsoleState({ model: value });
      return;
    }
    Modal.confirm({
      title: scope === "dataset" ? "使用数据集模型预测？" : "使用别的仓库训练出来的模型？",
      content:
        scope === "dataset"
          ? "数据集模型是在公开数据集上训练的，特征口径与当前仓库可能不同，预测效果可能变差。"
          : "这个模型是在别的仓库上训练的，代码风格和阈值口径都可能对不上，预测结果只能当参考。",
      okText: "仍然使用",
      cancelText: "取消",
      onOk: () => setConsoleState({ model: value }),
    });
  };

  const chooseCsv = async (file: File | null) => {
    setCsvError(null);
    setCsvRows(null);
    setCsvResult(null);
    setCsvFile(file);
    setCsvPreview(null);
    if (!file) return;
    try {
      setCsvPreview(await previewLocalCsv(file, 20));
    } catch (cause) {
      setCsvError(cause instanceof Error ? cause.message : "无法预览这个文件");
    }
  };

  const handleRun = async () => {
    if (selectedModel === null) return;
    setBusy(true);
    setError(null);
    try {
      if (dataSource === "csv") {
        if (csvFile === null) {
          setError("请先选择要预测的 CSV 文件");
          return;
        }
        const upload = await runPredictionFromCsv(csvFile, selectedModel);
        setCsvRows(upload.rows);
        setCsvResult(upload);
        setResult(null);
        return;
      }
      if (repo === null) return;
      setResult(
        await runPrediction({
          model_run_id: selectedModel,
          repository_id: repo,
        }),
      );
      setCsvRows(null);
      // 新预测写库后风险列表/趋势/评估都应刷新，不用用户手动点
      notifyDataChanged();
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setBusy(false);
    }
  };

  const csvColumns: ColumnsType<PredictionUploadRow> = [
    {
      title: "提交",
      dataIndex: "commit_hash",
      render: (value: string, row: PredictionUploadRow) => {
        const repositoryId = row.repository_id;
        return repositoryId != null ? (
          <Button
            type="link"
            size="small"
            className="csv-commit-link"
            style={{ padding: 0, height: "auto" }}
            onClick={() =>
              goTo({
                view: "detail",
                repo: repositoryId,
                commit: row.commit_hash,
              })
            }
          >
            <code className="mono">{value.slice(0, 10)}</code>
          </Button>
        ) : (
          <code className="mono">{value.slice(0, 10)}</code>
        );
      },
    },
    {
      title: "缺陷概率",
      dataIndex: "risk_probability",
      width: 140,
      align: "right",
      render: (value: number) => `${(value * 100).toFixed(1)}%`,
    },
    {
      title: "结论",
      dataIndex: "risk_level",
      width: 110,
      align: "center",
      render: (value: string) => (
        <Tag color={value === "HIGH" ? "red" : "green"}>
          {value === "HIGH" ? RISK_LABELS.HIGH : RISK_LABELS.LOW}
        </Tag>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 110,
      align: "center",
      render: (_, row) => {
        const repositoryId = row.repository_id;
        return repositoryId != null ? (
          <Button
            type="link"
            size="small"
            onClick={() => goTo({ view: "risks", repo: repositoryId })}
          >
            风险列表
          </Button>
        ) : null;
      },
    },
  ];

  const currentRepository =
    repositories.find((item) => item.id === repo) ?? null;

  /**
   * CSV 预测只支持 Kamei 14 维特征的模型。
   *
   * 原因：CSV 里的列就是那 14 个度量，语义向量没法从一个表格里提供。
   * 后端会直接拒绝（FEATURE_SET_MISMATCH），但那时候用户已经选了文件、
   * 点了按钮，才知道要换模型。这里提前判断，让提示出现在选择阶段。
   */
  const csvModelMismatch =
    dataSource === "csv" &&
    selectedModelMeta !== null &&
    selectedModelMeta.feature_set !== "kamei14";

  const selectableRepositories = useMemo(
    () => repositories.filter((item) => matchesDataSource(item, dataSource)),
    [repositories, dataSource],
  );
  const repoSelectable =
    repo !== null && selectableRepositories.some((item) => item.id === repo);

  const switchDataSource = (next: DataSource) => {
    setDataSource(next);
    setError(null);
    if (next === "csv") {
      setResult(null);
    } else {
      setCsvRows(null);
      setCsvResult(null);
    }
    if (
      next !== "csv" &&
      repo !== null &&
      !repositories.some(
        (item) => item.id === repo && matchesDataSource(item, next),
      )
    ) {
      setConsoleState({ repo: null, model: null });
    }
  };

  const canRun =
    selectedModel !== null &&
    !csvModelMismatch &&
    (dataSource === "csv" ? csvFile !== null : repoSelectable);

  return (
    <PageFrame
      eyebrow="模型与预测"
      title="预测"
      description="先选模型，再选要预测的数据。"
    >
      {/* 第一步：选模型 */}
      <SectionCard
        title={
          <LabelWithTip label="① 选择模型" title="这四类模型分别是什么">
            <p>按训练时用了谁的样本来分，一共三类：</p>
            <ul>
              <li>
                <strong>仓库模型</strong>：用某个仓库的样本训练。下拉里会标明是哪个仓库，
                当前仓库自己的排在前面，对它的代码风格最熟，有条件就优先用；
              </li>
              <li>
                <strong>全局模型</strong>：把所有仓库的样本合在一起训练，
                当前仓库还没训过模型时先用它顶一下；
              </li>
              <li>
                <strong>数据集模型</strong>：用导入的公开数据集训练，比如 Kamei 那份数据。
              </li>
            </ul>
            <p>
              选了别的仓库的模型或数据集模型，会先弹确认框：它们的代码风格与阈值口径
              可能和当前仓库对不上，分数只能当个参考。
            </p>
            <p>
              下拉默认只列最近一批训练的模型。想看更早那批，打开下面的「显示历史模型」。
            </p>
          </LabelWithTip>
        }
      >
        <div className="predict-form-source-row">
          <div className="ui-field predict-form-source">
            <span className="ui-field-label">模型来源</span>
            {/* 改成大按钮而不是 Segmented：
                Segmented 是一条窄带，三个来源挤在一起，既难看清也难点中。
                大按钮给足内边距与字间距，点选目标也更大。 */}
            {/* 复用三个页面共用的按钮组样式：模型来源与下面的数据来源
                必须长得一样，否则同一页里两组选项看起来像两种控件。 */}
            <div className="training-source-switch" role="radiogroup" aria-label="模型来源">
              {sourceOptions.map((option) => {
                const active = activeSource === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    className={`training-source-option${active ? " is-active" : ""}`}
                    onClick={() => {
                      setSourceKind(option.value as SourceKind);
                      setConsoleState({ model: null });
                    }}
                  >
                    {option.label}
                  </button>
                );
              })}
            </div>
          </div>
          {sourceKind === "dataset" && (
            <label className="ui-field predict-form-dataset">
              <span className="ui-field-label">数据集</span>
              <Select
                placeholder="选择数据集"
                aria-label="选择数据集"
                value={datasetKey ?? undefined}
                onChange={(value) => {
                  setDatasetKey(value);
                  setConsoleState({ model: null });
                }}
                options={datasets.map((item) => ({
                  value: item.dataset_key,
                  label: `${item.name}（${item.sample_count} 条）`,
                }))}
              />
            </label>
          )}
        </div>
        {/* 这里用 div 而不是 label：下面还会再放一个开关，
            一个 label 只能标注一个控件，套两个控件会让点标签时误触发另一个。 */}
        <div className="ui-field predict-form-model-wide">
          <span className="ui-field-label">使用模型</span>
          <Select
            placeholder="选择模型"
            aria-label="选择模型"
            value={selectedModel ?? undefined}
            onChange={pickModel}
            options={modelOptions}
          />
          <label className="filter-check predict-model-history">
            <Switch
              size="small"
              checked={showHistory}
              onChange={setShowHistory}
              aria-label="显示历史模型"
            />
            <span className="muted">
              显示历史模型
              {hiddenHistoryCount > 0 && !showHistory ? `（已收起 ${hiddenHistoryCount} 条）` : ""}
            </span>
          </label>
        </div>
      </SectionCard>

      {/* 第二步：选数据 */}
      <SectionCard
        title={
          <LabelWithTip label="② 选择要预测的数据" title="三种数据来源">
            <p>
              <strong>已有仓库</strong>：仓库已解析、特征已算好，直接打分，适合重新预测或换模型对比。
            </p>
            <p>
              <strong>没打标签的仓库</strong>：同样可以预测。模型只需要该仓库已按所选特征集
              （14 维或代码语义）算好的特征，不需要人工标注过的缺陷结论。打完分正好用来决定先审哪几条。
            </p>
            <p>
              <strong>上传 CSV</strong>：手头只有一份提交清单、还没入库时使用。
            </p>
          </LabelWithTip>
        }
      >
        <div className="training-source-switch">
          <button
            type="button"
            aria-pressed={dataSource === "repo"}
            className={`training-source-option${dataSource === "repo" ? " is-active" : ""}`}
            onClick={() => switchDataSource("repo")}
          >
            已有仓库
          </button>
          <button
            type="button"
            aria-pressed={dataSource === "unlabeled"}
            className={`training-source-option${dataSource === "unlabeled" ? " is-active" : ""}`}
            onClick={() => switchDataSource("unlabeled")}
          >
            没打标签的仓库
          </button>
          <button
            type="button"
            aria-pressed={dataSource === "csv"}
            className={`training-source-option${dataSource === "csv" ? " is-active" : ""}`}
            onClick={() => switchDataSource("csv")}
          >
            上传 CSV
          </button>
        </div>

        {dataSource === "csv" ? (
          <>
            <div className="upload-strip">
              <label className="file-picker" htmlFor="predict-csv">
                <span className="file-picker-title">选择 CSV 文件</span>
                <span className="file-picker-hint">
                  需含 commit_hash 与 Kamei 14 维特征
                </span>
                <input
                  id="predict-csv"
                  aria-label="选择待预测 CSV"
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(event) => {
                    void chooseCsv(event.target.files?.[0] ?? null);
                  }}
                />
                {csvFile && <span className="file-picker-selected">{csvFile.name}</span>}
              </label>
              <div className="upload-strip-actions">
                <Button
                  type="primary"
                  size="large"
                  loading={busy}
                  disabled={!canRun}
                  onClick={() => void handleRun()}
                >
                  开始预测
                </Button>
              </div>
            </div>
            {csvModelMismatch && (
              <Alert
                type="warning"
                showIcon
                style={{ marginTop: 12 }}
                message="这个模型用不了 CSV 预测"
                description={`当前选中的是「${featureSetLabel(
                  selectedModelMeta?.feature_set ?? "",
                )}」模型。CSV 里只有 Kamei 14 维特征，语义特征没法从表格里提供，请回上面换成 Kamei 14 维的模型。`}
              />
            )}
            {csvError && (
              <Alert type="warning" showIcon message={csvError} style={{ marginTop: 12 }} />
            )}
            {csvPreview && csvPreview.headers.length > 0 && (
              <div className="csv-preview">
                <div className="csv-preview-head">
                  <strong>文件内容预览</strong>
                  <span className="muted">
                    共 {csvPreview.headers.length} 列 · 展示前 {csvPreview.rows.length} 行
                  </span>
                </div>
                <Table
                  size="small"
                  rowKey={(_, index) => String(index)}
                  columns={csvPreview.headers.map((header, index) => ({
                    title: header || `第 ${index + 1} 列`,
                    key: String(index),
                    width: 150,
                    ellipsis: true,
                    render: (_: unknown, row: { cells: string[] }) => row.cells[index] ?? "",
                  }))}
                  dataSource={csvPreview.rows.map((cells, index) => ({ key: index, cells }))}
                  pagination={false}
                  scroll={{ x: Math.max(600, csvPreview.headers.length * 150), y: 280 }}
                />
              </div>
            )}
          </>
        ) : (
          <>
            <div className="predict-data-block">
              <div className="ui-field predict-form-repo">
                <span className="ui-field-label">
                  <LabelWithTip
                    label={dataSource === "unlabeled" ? "选择没打标签的仓库" : "选择仓库"}
                    title="没打标签也能预测"
                  >
                    <p>
                      预测只依赖<strong>已经算好的特征</strong>（14 维或代码语义，取决于模型口径），不需要人工标注的缺陷结论。
                    </p>
                    <p>
                      一个刚解析完、还没跑过 SZZ 标注的仓库也能预测。
                      打完分正好用来看哪些提交值得先审，审完的结论回头补标注。
                    </p>
                    <p>两种来源的差别只在数据有没有标签，调用的是同一个预测接口。</p>
                  </LabelWithTip>
                </span>
                <Select
                  placeholder={
                    selectableRepositories.length === 0
                      ? "没有可选的仓库"
                      : "选择仓库"
                  }
                  aria-label="预测目标仓库"
                  disabled={selectableRepositories.length === 0}
                  value={repoSelectable ? (repo ?? undefined) : undefined}
                  onChange={(value) => {
                    setConsoleState({ repo: value, model: null });
                    setResult(null);
                  }}
                  options={selectableRepositories.map((item) => ({
                    value: item.id,
                    label:
                      dataSource === "unlabeled"
                        ? `${formatRepositoryLabel(item)} · ${item.commits} 条提交未标注`
                        : formatRepositoryLabel(item),
                  }))}
                />
                {selectableRepositories.length === 0 && (
                  <Alert
                    type="info"
                    showIcon
                    style={{ marginTop: 8 }}
                    message={
                      dataSource === "unlabeled"
                        ? "还没有已解析、未标注的仓库"
                        : "还没有已标注的仓库"
                    }
                    description={
                      dataSource === "unlabeled"
                        ? "接入仓库时在「跳过缺陷标注（SZZ）」开关打开，分析完成后即可在这里为它的提交打分。"
                        : "仓库分析完成且已写入 SZZ 缺陷标签后，会出现在这里。"
                    }
                  />
                )}
                {currentRepository && dataSource === "unlabeled" && repoSelectable && (
                  <span className="ui-field-hint">
                    该仓库已解析 {currentRepository.commits} 条提交，尚未打标签；预测会为其中特征完整的提交打分。
                  </span>
                )}
              </div>
              <div className="predict-form-actions">
                <Button
                  type="primary"
                  size="large"
                  loading={busy}
                  disabled={!canRun}
                  onClick={() => void handleRun()}
                >
                  开始预测
                </Button>
                <span className="muted">
                  {selectedModel === null
                    ? "请先选择一个模型"
                    : repoSelectable
                      ? ""
                      : dataSource === "unlabeled"
                        ? "请先选择未标注的仓库"
                        : "请先选择仓库"}
                </span>
              </div>
            </div>
          </>
        )}

        {error && (
          <Alert type="error" showIcon message={error} style={{ marginTop: 16 }} />
        )}
      </SectionCard>

      {/* 结果 */}
      <SectionCard title="预测结果">
        {selectableRepositories.length === 0 && dataSource !== "csv" ? (
          <DataState
            kind="empty"
            title="没有可预测的仓库"
            message={
              dataSource === "unlabeled"
                ? "接入仓库时打开「跳过缺陷标注」，分析完成后即可在这里预测。"
                : "先接入一个仓库并完成分析，待有缺陷标签后再回来预测。"
            }
          />
        ) : csvRows ? (
          <>
            {csvResult && (
              <div
                className="predict-result-foot"
                role="status"
                data-testid="csv-result-summary"
              >
                已预测 {csvResult.predicted} 条，跳过 {csvResult.skipped} 条，
                其中 {csvResult.high_risk} 条判定为{RISK_LABELS.HIGH}。
              </div>
            )}
            <Table
              rowKey="commit_hash"
              size="small"
              dataSource={csvRows}
              columns={csvColumns}
              pagination={csvRows.length > 20 ? { pageSize: 20 } : false}
              locale={{ emptyText: "没有可预测的提交" }}
            />
          </>
        ) : result === null ? (
          <div className="predict-result-empty">
            <span className="predict-result-mark" aria-hidden="true">
              →
            </span>
            <strong>尚未发起预测</strong>
          </div>
        ) : (
          <div className="predict-result-done">
            <div className="predict-result-head">
              <span className="predict-result-status">
                <i className="predict-result-check" aria-hidden="true">
                  ✓
                </i>
                预测完成
              </span>
              <Button
                type="primary"
                size="large"
                onClick={() =>
                  goTo({
                    view: "risks",
                    repo: result.repository_id,
                    model: result.model_run_id,
                    page: 1,
                  })
                }
              >
                查看风险列表
              </Button>
            </div>
            <div className="predict-result-grid">
              <div className="predict-result-stat">
                <span>预测提交</span>
                <strong>{result.predicted}</strong>
              </div>
              <div className="predict-result-stat">
                <span>跳过</span>
                <strong>{result.skipped}</strong>
              </div>
              <div className="predict-result-stat is-model">
                <span>使用模型</span>
                <strong title={result.model_name}>{result.model_name}</strong>
              </div>
            </div>
            <div className="predict-result-foot">
              <Tag color="blue">
                {scopeLabel(result.model_scope)} · {featureSetLabel(result.feature_set)}
              </Tag>
            </div>
          </div>
        )}
      </SectionCard>

      {/* 兜底说明：问号替代小字 */}
      <p className="predict-foot-note">
        模型输出的是「这条提交引入缺陷的概率」，不是确定结论。
        <HelpTip title="概率怎么理解">
          <p>概率来自训练好的分类模型，表示在这批历史样本学到的规律下，这条提交有多像缺陷引入。</p>
          <p>它反映的是相关性，不能当作因果判断，也不保证正确。风险高只说明值得优先看一眼。概率低于阈值的提交不会出现在风险列表里。</p>
        </HelpTip>
      </p>
    </PageFrame>
  );
}
