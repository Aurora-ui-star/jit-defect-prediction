import { Alert, Button, Select, Space, Tag } from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import { fetchModels, modelLabel } from "../api/models";
import { runPrediction } from "../api/predictions";
import { fetchRepositories } from "../api/repositories";
import type { PredictionRunResult } from "../api/predictions";
import type { Repository } from "../api/types";
import { PageFrame } from "../components/console/PageFrame";
import { SectionCard } from "../components/console/SectionCard";
import { DataState } from "../components/console/DataState";
import { goTo, setConsoleState, useConsoleState } from "../state/consoleState";
import { DemoPredictPage } from "./DemoPredictPage";

function repoLabel(repo: Repository): string {
  return repo.url.replace(/^https?:\/\/github\.com\//, "");
}

/** 预测页（九宫格 ⑤）：选模型 + 选待预测仓库，发起预测并展示风险分布。 */
function scopeLabel(result: PredictionRunResult): string {
  if (result.model_scope === "global") return "全局模型";
  if (result.model_scope === "cross") return "跨仓库模型";
  return "本仓库模型";
}

export function PredictPage() {
  const { demo } = useConsoleState();
  if (demo) return <DemoPredictPage />;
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
      // 只展示本仓库模型与全局模型；未训练的仓库可用全局模型兜底
      setModels(
        data.items.filter(
          (item) =>
            item.repository_id === repo ||
            // 只把真正的全局模型列为兜底；历史无归属模型（如 cnn-3-1）不算
            (item.repository_id === null && item.name.startsWith("global-")),
        ),
      );
    } catch (cause) {
      setError(asApiError(cause).message);
    }
  }, [repo]);

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  const selectedModel = useMemo(() => {
    if (model !== null) return model;
    return models[0]?.id ?? null;
  }, [model, models]);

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
      description="选一个模型与一个待预测仓库，对仓库内的提交批量打分；预测完成后可在风险列表查看结果。"
    >
      <SectionCard title="发起预测" description="⑤ 模型预测">
        <Space wrap size="middle" style={{ marginBottom: 16 }}>
          <span className="muted">待预测仓库</span>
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
              label: repoLabel(item),
            }))}
          />
          <span className="muted">模型</span>
          <Select
            style={{ minWidth: 260 }}
            placeholder="选择模型"
            value={selectedModel ?? undefined}
            onChange={(value) => setConsoleState({ model: value })}
            options={models.map((item) => ({
              value: item.id,
              label: `${item.name}（${modelLabel(item.model_type)} · AUC ${
                item.auc === null ? "—" : item.auc.toFixed(3)
              }）`,
            }))}
          />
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
            选择仓库与模型后点击「发起预测」；跨仓库预测会在结果中标注模型来源。
            发起预测后，该仓库的风险列表会改为展示这个模型的结果。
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
    </PageFrame>
  );
}
