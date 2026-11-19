import { Alert, Button, Checkbox, Segmented, Select, Space, Tag } from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import { fetchModels } from "../api/models";
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { runPrediction } from "../api/predictions";
import { fetchRepositories } from "../api/repositories";
import type { PredictionRunResult } from "../api/predictions";
import type { Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
} from "../utils/repositoryLabel";
import { modelDisplayName } from "../utils/modelTable";
import { modelOrderIndex } from "../utils/modelOrder";

/** 预测页（九宫格 ⑤）：选模型 + 选待预测仓库，发起预测并展示风险分布。 */
function scopeLabel(result: PredictionRunResult): string {
  if (result.model_scope === "global") return "全局模型";
  if (result.model_scope === "cross") return "跨仓库模型";
  return "本仓库模型";
}

function modelSourceLabel(
  model: {
    repository_id?: number | null;
    data_source?: "repository" | "public_dataset" | "global";
    dataset_name?: string | null;
  },
  repositories: Repository[],
): string {
  if (model.data_source === "public_dataset") {
    return model.dataset_name ? `公开数据集 · ${model.dataset_name}` : "公开数据集";
  }
  return formatRepositoryLabelById(model.repository_id, repositories);
}

export function PredictPage() {
  return <PredictPageInner />;
}

function PredictPageInner() {
  const { repo, model } = useConsoleState();
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [models, setModels] = useState<
    Awaited<ReturnType<typeof fetchModels>>["items"]
  >([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PredictionRunResult | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [sourceKind, setSourceKind] = useState<SourceKind>("repo");
  const [datasetKey, setDatasetKey] = useState<string | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);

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
    if (repo === null) {
      setModels([]);
      return;
    }
    try {
      const data = await fetchModels();
      // 展示全部模型并在选项中标注来源仓库：这样既能默认选本仓库模型，
      // 也能显式做跨仓库预测；来源会在结果里再次确认。
      setModels(data.items);
    } catch (cause) {
      setError(asApiError(cause).message);
    }
  }, [repo]);

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  useEffect(() => {
    fetchDatasets()
      .then((data) => setDatasets(data.items ?? []))
      .catch(() => setDatasets([]));
  }, []);

  type ModelItem = (typeof models)[number];
  type SourceKind = "repo" | "global" | "dataset" | "cross";

  /** 当前目标仓库下的模型来源：本仓库 / 全局 / 数据集 / 其他仓库。 */
  const scopeOfModel = useCallback(
    (item: ModelItem): SourceKind => {
      if (item.repository_id != null) {
        return item.repository_id === repo ? "repo" : "cross";
      }
      return item.scope === "dataset" || item.data_source === "public_dataset"
        ? "dataset"
        : "global";
    },
    [repo],
  );

  const pools = useMemo(() => {
    const groups: Record<SourceKind, ModelItem[]> = {
      repo: [],
      global: [],
      dataset: [],
      cross: [],
    };
    for (const item of models) groups[scopeOfModel(item)].push(item);
    return groups;
  }, [models, scopeOfModel]);

  const latestByAlgorithm = useCallback((pool: ModelItem[]) => {
    const picked = new Map<string, ModelItem>();
    for (const item of pool) {
      const previous = picked.get(item.model_type);
      if (previous === undefined) {
        picked.set(item.model_type, item);
        continue;
      }
      const previousTime = previous.trained_at ?? "";
      const itemTime = item.trained_at ?? "";
      if (
        (item.is_active && !previous.is_active) ||
        (item.is_active === previous.is_active && itemTime > previousTime)
      ) {
        picked.set(item.model_type, item);
      }
    }
    return [...picked.values()].sort(
      (left, right) => modelOrderIndex(left.model_type) - modelOrderIndex(right.model_type),
    );
  }, []);

  /** 每个来源池拆成「每算法最新」与「其余历史」两组，避免历史版本淹没主列表。 */
  const splitLatest = useCallback(
    (pool: ModelItem[]) => {
      const latest = latestByAlgorithm(pool);
      const latestIds = new Set(latest.map((item) => item.id));
      const history = pool
        .filter((item) => !latestIds.has(item.id))
        .sort((left, right) =>
          (right.trained_at ?? "").localeCompare(left.trained_at ?? ""),
        );
      return { latest, history };
    },
    [latestByAlgorithm],
  );

  const datasetOptions = useMemo(() => {
    const names = new Map(datasets.map((item) => [item.dataset_key, item.name]));
    const keys = new Set(
      pools.dataset
        .map((item) => item.dataset_key)
        .filter((key): key is string => Boolean(key)),
    );
    return [...keys].map((key) => ({
      value: key,
      label: names.get(key) ?? key,
    }));
  }, [pools.dataset, datasets]);

  const sourceOptions = useMemo(() => {
    const options: { value: SourceKind; label: string }[] = [
      { value: "repo", label: "仓库模型" },
      { value: "global", label: "全局模型" },
      { value: "dataset", label: "数据集模型" },
    ];
    if (pools.cross.length > 0) {
      options.push({ value: "cross", label: "其他仓库" });
    }
    return options;
  }, [pools]);

  const currentPool = useMemo(() => {
    if (sourceKind !== "dataset") return pools[sourceKind];
    if (datasetKey === null) return [];
    return pools.dataset.filter((item) => item.dataset_key === datasetKey);
  }, [pools, sourceKind, datasetKey]);

  const visibleModels = useMemo(
    () => latestByAlgorithm(currentPool),
    [currentPool, latestByAlgorithm],
  );

  // 没有本仓库模型时默认退到全局模型；用户仍可手动切回。
  useEffect(() => {
    if (repo === null || models.length === 0) return;
    if (sourceKind === "repo" && pools.repo.length === 0 && pools.global.length > 0) {
      setSourceKind("global");
    }
  }, [repo, models, pools, sourceKind]);

  // 切到数据集来源时自动选中第一个可用数据集。
  useEffect(() => {
    if (sourceKind !== "dataset") return;
    const keys = datasetOptions.map((item) => item.value);
    if (datasetKey === null || !keys.includes(datasetKey)) {
      setDatasetKey(keys[0] ?? null);
    }
  }, [sourceKind, datasetOptions, datasetKey]);

  const selectedModel = useMemo(() => {
    if (model !== null) return model;
    return (
      (visibleModels.find((item) => item.is_active) ?? visibleModels[0])?.id ?? null
    );
  }, [model, visibleModels]);

  const modelOptions = useMemo(() => {
    const toOption = (item: ModelItem, withTime = false) => ({
      value: item.id,
      label: `${modelDisplayName(item)}（${modelSourceLabel(item, repositories)} · AUC ${
        item.auc === null ? "—" : item.auc.toFixed(3)
      }${withTime ? ` · ${(item.trained_at ?? "").replace("T", " ").slice(0, 16)}` : ""}）`,
    });
    const groups: { label: string; options: { value: number; label: string }[] }[] = [];
    const { latest, history } = splitLatest(currentPool);
    if (latest.length > 0) {
      groups.push({ label: "可选模型", options: latest.map((item) => toOption(item)) });
    }
    if (showHistory && history.length > 0) {
      groups.push({
        label: "历史版本",
        options: history.map((item) => toOption(item, true)),
      });
    }
    // URL 里可能带着上一次选中的旧模型；即使它不在「每算法最新」里，
    // 也单独放进一个分组，保证下拉框能显示名称，而不是靠自动打开历史列表。
    const knownIds = new Set(groups.flatMap((group) => group.options.map((item) => item.value)));
    if (model !== null && !knownIds.has(model)) {
      const selected = models.find((item) => item.id === model);
      if (selected) {
        groups.unshift({ label: "当前选择", options: [toOption(selected, true)] });
      }
    }
    return groups.filter((group) => group.options.length > 0);
  }, [currentPool, models, repositories, showHistory, splitLatest, model]);

  const handleRun = async () => {
    if (repo === null || selectedModel === null) return;
    setBusy(true);
    setError(null);
    try {
      setResult(
        await runPrediction({
          model_run_id: selectedModel,
          repository_id: repo,
        }),
      );
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageFrame
      eyebrow="模型与预测"
      title="预测"
      description="先选预测目标仓库，再选使用模型；模型可来自本仓库、其他仓库或全局兜底。预测完成后可在风险列表查看结果。"
    >
      <SectionCard title="发起预测" description="⑤ 模型预测">
        <Space wrap size="middle" style={{ marginBottom: 16 }}>
          <span className="muted">预测目标仓库</span>
          <Select
            style={{ minWidth: 240 }}
            placeholder="选择仓库"
            value={repo ?? undefined}
            onChange={(value) => {
              setConsoleState({ repo: value, model: null });
              setResult(null);
            }}
            options={repositories.map((item) => ({
              value: item.id,
              label: formatRepositoryLabel(item),
            }))}
          />
          <span className="muted">模型来源</span>
          <Segmented
            aria-label="模型来源"
            value={sourceKind}
            onChange={(value) => {
              setSourceKind(value as SourceKind);
              setConsoleState({ model: null });
            }}
            options={sourceOptions}
          />
          {sourceKind === "dataset" && (
            <Select
              aria-label="选择数据集"
              style={{ minWidth: 220 }}
              placeholder="选择数据集"
              value={datasetKey ?? undefined}
              onChange={(value) => {
                setDatasetKey(value ?? null);
                setConsoleState({ model: null });
              }}
              options={datasetOptions}
            />
          )}
          <span className="muted">使用模型</span>
          <Select
            style={{ minWidth: 360 }}
            placeholder="选择模型"
            value={selectedModel ?? undefined}
            onChange={(value) => setConsoleState({ model: value })}
            showSearch
            optionFilterProp="label"
            options={modelOptions}
          />
          <Checkbox
            checked={showHistory}
            onChange={(event) => setShowHistory(event.target.checked)}
          >
            显示其他仓库与历史版本
          </Checkbox>
          <Button
            type="primary"
            loading={busy}
            disabled={repo === null || selectedModel === null}
            onClick={() => void handleRun()}
          >
            发起预测
          </Button>
        </Space>

        {error && (
          <Alert
            type="error"
            showIcon
            message={error}
            style={{ marginBottom: 16 }}
          />
        )}

        {repositories.length === 0 ? (
          <DataState
            kind="empty"
            title="还没有仓库"
            message="先接入一个仓库并完成分析，再回来预测。"
          />
        ) : result === null ? (
          <p className="muted">
            默认优先选择目标仓库自己的模型；如果该仓库没有模型，会退回全局兜底模型。
            选择其他仓库的模型会在结果中标注「跨仓库模型」。发起预测后，该仓库的风险列表会改为展示这个模型的结果。
          </p>
        ) : (
          <div>
            <p>
              已用 <strong>{result.model_name}</strong>（{scopeLabel(result)}，
              {result.feature_set}
              ）预测 <strong>{result.predicted}</strong> 条提交。
            </p>
            <Space size="middle" wrap>
              <Tag color="blue">跳过 {result.skipped} 条（特征不完整）</Tag>
              <Button
                type="link"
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
            </Space>
          </div>
        )}
      </SectionCard>

      <SectionCard
        title="一次预测会做什么"
        description="预测不会重新训练模型，只会用选定模型给目标仓库的提交打分，并替换该仓库当前的风险列表。"
      >
        <div className="predict-guide-grid">
          <div>
            <span className="panel-kicker">01</span>
            <h3>选择目标仓库</h3>
            <p>仓库必须已经完成解析和特征计算；没有可用模型时会尝试全局兜底。</p>
          </div>
          <div>
            <span className="panel-kicker">02</span>
            <h3>选择模型来源</h3>
            <p>默认优先本仓库生效模型，其次全局兜底；跨仓库与历史版本在需要时展开。</p>
          </div>
          <div>
            <span className="panel-kicker">03</span>
            <h3>查看风险结果</h3>
            <p>预测完成后风险列表、详情、趋势与分布都会跟随这次使用的模型。</p>
          </div>
        </div>
      </SectionCard>
    </PageFrame>
  );
}
