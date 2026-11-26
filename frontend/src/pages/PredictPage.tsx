import { Alert, Button, Modal, Segmented, Select, Tag } from "antd";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { fetchModels } from "../api/models";
import { runPrediction } from "../api/predictions";
import { fetchRepositories } from "../api/repositories";
import type { PredictionRunResult } from "../api/predictions";
import type { ModelScope, Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
} from "../utils/repositoryLabel";
import { modelDisplayName } from "../utils/modelTable";
import { notifyDataChanged } from "../hooks/useAutoRefresh";
import { DemoPredictPage } from "./DemoPredictPage";

/** 预测页（九宫格 ⑤）：选模型 + 选待预测仓库，发起预测并展示风险分布。 */
function scopeLabel(result: PredictionRunResult): string {
  if (result.model_scope === "global") return "全局模型";
  if (result.model_scope === "dataset") return "数据集模型";
  if (result.model_scope === "cross") return "跨仓库模型";
  return "本仓库模型";
}

type ModelRow = Awaited<ReturnType<typeof fetchModels>>["items"][number];

/** 预测页的模型来源筛选：仓库 / 全局 / 数据集 / 其他仓库。 */
type SourceKind = "repo" | "global" | "dataset" | "cross";

function scopeOfModel(model: ModelRow, repositoryId: number | null): ModelScope {
  // 后端返回的 scope 是模型自身的归属，不是「相对当前目标仓库」的关系：
  // 别仓库训练的模型自身 scope 也是 repo，这里必须按目标仓库重新判定。
  if (model.repository_id == null) {
    return model.scope === "dataset" ? "dataset" : "global";
  }
  return model.repository_id === repositoryId ? "repo" : "cross";
}

/** 本仓库模型之外的选择都提示「可能变差」，避免误用导致指标下降。 */
function needsConfirm(scope: ModelScope): boolean {
  return scope === "cross" || scope === "dataset";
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
      .then((data) => {
        setDatasets(data.items);
        setDatasetKey((current) => current ?? data.items[0]?.dataset_key ?? null);
      })
      .catch(() => setDatasets([]));
  }, []);

  /** 选项按来源分组：本仓库 → 全局 → 数据集 → 其他仓库。 */
  const modelOptions = useMemo(() => {
    const groups: Record<string, { value: number; label: string }[]> = {
      repo: [],
      global: [],
      dataset: [],
      cross: [],
    };
    for (const item of models) {
      const scope = scopeOfModel(item, repo);
      if (scope !== sourceKind) continue;
      if (scope === "dataset" && datasetKey !== null && item.dataset_key !== datasetKey)
        continue;
      const owner =
        scope === "dataset"
          ? (item.dataset_key ?? "数据集")
          : scope === "cross"
            ? formatRepositoryLabelById(item.repository_id, repositories)
            : "";
      const suffix =
        scope === "global"
          ? "全局兜底"
          : scope === "dataset"
            ? owner
            : scope === "cross"
              ? owner
              : "本仓库";
      groups[scope].push({
        value: item.id,
        label: `${modelDisplayName(item)} · ${suffix} · AUC ${
          item.auc === null ? "—" : item.auc.toFixed(3)
        }`,
      });
    }
    const labels: Record<string, string> = {
      repo: "本仓库模型",
      global: "全局模型",
      dataset: "数据集模型",
      cross: "其他仓库模型",
    };
    return (["repo", "global", "dataset", "cross"] as const)
      .filter((scope) => groups[scope].length > 0)
      .map((scope) => ({ label: labels[scope], options: groups[scope] }));
  }, [models, repo, repositories, sourceKind, datasetKey]);

  /** 当前来源下可选模型的扁平列表，默认取第一个。 */
  const availableModelIds = useMemo(
    () => modelOptions.flatMap((group) => group.options.map((item) => item.value)),
    [modelOptions],
  );

  const selectedModel = useMemo(() => {
    if (model !== null && availableModelIds.includes(model)) return model;
    return availableModelIds[0] ?? null;
  }, [model, availableModelIds]);

  /** 来源选项：其他仓库的模型只有存在时才出现。 */
  const sourceOptions = useMemo(() => {
    const options = [
      { value: "repo", label: "仓库模型" },
      { value: "global", label: "全局模型" },
      { value: "dataset", label: "数据集模型" },
    ];
    if (models.some((item) => scopeOfModel(item, repo) === "cross")) {
      options.push({ value: "cross", label: "其他仓库" });
    }
    return options;
  }, [models, repo]);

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
    const hasRepoModel = models.some(
      (item) => scopeOfModel(item, repo) === "repo",
    );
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
      title: scope === "dataset" ? "使用数据集模型预测？" : "使用其他仓库的模型预测？",
      content:
        scope === "dataset"
          ? "数据集模型是在公开数据集上训练的，特征口径与当前仓库可能不同，预测效果可能变差。"
          : "这个模型来自其他仓库，代码风格与阈值口径可能不同，预测效果可能变差。",
      okText: "仍然使用",
      cancelText: "取消",
      onOk: () => setConsoleState({ model: value }),
    });
  };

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
      // 新预测写库后风险列表/趋势/评估都应刷新，不用用户手动点
      notifyDataChanged();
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

    >
      <SectionCard title="发起预测" className="predict-card">
        <div className="predict-form">
          <label className="ui-field predict-form-repo">
            <span className="ui-field-label">预测目标仓库</span>
            <Select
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
          </label>
          <div className="predict-form-source-row">
            <label className="ui-field predict-form-source">
              <span className="ui-field-label">模型来源</span>
              <Segmented
                aria-label="模型来源"
                value={sourceKind}
                onChange={(value) => {
                  setSourceKind(value as SourceKind);
                  setConsoleState({ model: null });
                }}
                options={sourceOptions}
              />
            </label>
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
          <div className="predict-form-actions">
            <label className="ui-field predict-form-model">
              <span className="ui-field-label">使用模型</span>
              <Select
                placeholder="选择模型"
                value={selectedModel ?? undefined}
                onChange={pickModel}
                options={modelOptions}
              />
            </label>
            <Button
              type="primary"
              size="large"
              loading={busy}
              disabled={repo === null || selectedModel === null}
              onClick={() => void handleRun()}
            >
              发起预测
            </Button>
          </div>
        </div>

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
        ) : (
          <div className="predict-result-panel">
            {result === null ? (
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
                    <i className="predict-result-check" aria-hidden="true">✓</i>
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
                    {scopeLabel(result)} · {result.feature_set}
                  </Tag>
                </div>
              </div>
            )}
          </div>
        )}
      </SectionCard>
    </PageFrame>
  );
}
