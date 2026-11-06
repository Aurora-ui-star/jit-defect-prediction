import { Alert, Card, Col, Row, Select, Statistic, Table, Tag } from "antd";
import { useEffect, useState } from "react";

import { apiGet, asApiError } from "../api/client";
import { PageFrame } from "../components/console/PageFrame";
import { useConsoleState } from "../state/consoleState";

/**
 * 临时调试页（变更 `add-debug-console`，skip_specs）。
 *
 * 回答两件事：深层语义特征有没有真的进模型（消融对比）、8 个模型各自练成什么样。
 * 测试完成后按该变更 tasks.md 第 3 节整块删除。
 */

interface RepoOption {
  id: number;
  url: string;
  status: string;
}

interface RepositoryInfo extends RepoOption {
  stage: string | null;
  max_commits: number | null;
  last_analyzed_at: string | null;
}

interface ModelRow {
  id: number;
  name: string;
  model_type: string;
  feature_set: string;
  is_active: boolean;
  is_current?: boolean;
  auc: number;
  f1: number;
  precision: number;
  mcc: number;
  popt: number;
  recall_at_20pct_loc: number;
}

interface AblationItem {
  feature_set: string;
  available: boolean;
  features?: number;
  auc?: number;
  f1?: number;
  precision?: number;
  reason?: string;
}

interface DebugOverview {
  repository: RepositoryInfo;
  commits: { total: number; labeled: number; defects: number };
  features: {
    sample_rows: number;
    with_semantic: number;
    semantic_dim: number;
    by_set: Array<{ feature_set: string; rows: number; with_semantic: number }>;
  };
  models: ModelRow[];
  predictions: { total: number; by_level: Record<string, number> };
  ablation: {
    available: boolean;
    train?: number;
    test?: number;
    results?: AblationItem[];
    reason?: string;
  };
}

/** 指标统一保留 4 位小数；缺失值显示破折号，避免出现 NaN。 */
function fmt(value: number | undefined): string {
  return value == null ? "—" : value.toFixed(4);
}

export function DebugPage() {
  // 调试台原先收一个 initialRepositoryId prop，现在与其它页面共用 URL 里的仓库
  const initialRepositoryId = useConsoleState().repo;
  const [repos, setRepos] = useState<RepoOption[]>([]);
  const [repoId, setRepoId] = useState<number | null>(initialRepositoryId);
  const [data, setData] = useState<DebugOverview | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiGet<{ items: RepoOption[] }>("/repositories?page=1&page_size=50")
      .then((page) => {
        setRepos(page.items);
        setRepoId((prev) => prev ?? page.items[0]?.id ?? null);
      })
      .catch((err) => setError(asApiError(err).message));
  }, []);

  useEffect(() => {
    if (repoId === null) return;
    setLoading(true);
    setError("");
    apiGet<DebugOverview>(`/debug/overview?repository_id=${repoId}`)
      .then(setData)
      .catch((err) => setError(asApiError(err).message))
      .finally(() => setLoading(false));
  }, [repoId]);

  const modelColumns = [
    {
      title: "模型",
      dataIndex: "name",
      render: (_: unknown, row: ModelRow) => (
        <span>
          {row.name} <Tag>{row.model_type}</Tag>{" "}
          <Tag color="blue">{row.feature_set}</Tag>
          {row.is_active && <Tag color="green">全局生效</Tag>}
          {row.is_current && <Tag color="gold">当前使用</Tag>}
        </span>
      ),
    },
    {
      title: "AUC",
      dataIndex: "auc",
      align: "right" as const,
      className: "num-cell",
      render: (_: unknown, row: ModelRow) => fmt(row.auc),
    },
    {
      title: "F1",
      dataIndex: "f1",
      align: "right" as const,
      className: "num-cell",
      render: (_: unknown, row: ModelRow) => fmt(row.f1),
    },
    {
      title: "Precision",
      dataIndex: "precision",
      align: "right" as const,
      className: "num-cell",
      render: (_: unknown, row: ModelRow) => fmt(row.precision),
    },
    {
      title: "MCC",
      dataIndex: "mcc",
      align: "right" as const,
      className: "num-cell",
      render: (_: unknown, row: ModelRow) => fmt(row.mcc),
    },
    {
      title: "Popt",
      dataIndex: "popt",
      align: "right" as const,
      className: "num-cell",
      render: (_: unknown, row: ModelRow) => fmt(row.popt),
    },
    {
      title: "Recall@20%LOC",
      dataIndex: "recall_at_20pct_loc",
      align: "right" as const,
      className: "num-cell",
      render: (_: unknown, row: ModelRow) => fmt(row.recall_at_20pct_loc),
    },
  ];

  const ablation = data?.ablation;

  return (
    <PageFrame
      eyebrow="验收与调试"
      title="调试台"
      description="只读接口，不写库。用于核对深层语义特征是否进入模型与每个模型的训练指标。"
      actions={<Tag color="gold">临时</Tag>}
    >

      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        <Col>
          <Select<number>
            style={{ minWidth: 460 }}
            value={repoId ?? undefined}
            placeholder="选择仓库"
            onChange={(value) => setRepoId(value)}
            options={repos.map((repo) => ({
              value: repo.id,
              label: `#${repo.id} ${repo.url}（${repo.status}）`,
            }))}
          />
        </Col>
      </Row>

      {error && <Alert type="error" message={`加载失败：${error}`} style={{ marginBottom: 16 }} />}
      {loading && <p className="muted">加载中…</p>}

      {data && (
        <>
          <Row gutter={[12, 12]}>
            <Col xs={12} md={6}>
              <Card>
                <Statistic title="提交数" value={data.commits.total} />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card>
                <Statistic
                  title="已标注 / 其中缺陷提交"
                  value={`${data.commits.labeled} / ${data.commits.defects}`}
                />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card>
                <Statistic
                  title="含语义向量的样本"
                  value={`${data.features.with_semantic} / ${data.features.sample_rows}`}
                />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card>
                <Statistic title="语义向量维度" value={data.features.semantic_dim || "未提取"} />
              </Card>
            </Col>
          </Row>

          <Card title="语义特征消融对比（同一时间切分 + 逻辑回归）" style={{ marginTop: 16 }}>
            {!ablation?.available && <p className="muted">{ablation?.reason ?? "暂无数据"}</p>}
            {ablation?.available && (
              <>
                <p className="muted">
                  训练 {ablation.train} 条 / 测试 {ablation.test} 条。结论仅代表线性模型在该切分下的表现，
                  用于判断「加上语义维度后指标是否变化」。
                </p>
                <Row gutter={[12, 12]}>
                  {(ablation.results ?? []).map((item) => (
                    <Col xs={24} md={12} key={item.feature_set}>
                      <Card size="small" title={item.feature_set}>
                        {!item.available && <p className="muted">{item.reason ?? "不可用"}</p>}
                        {item.available && (
                          <Row gutter={[12, 12]}>
                            <Col span={6}>
                              <Statistic title="特征数" value={item.features ?? 0} />
                            </Col>
                            <Col span={6}>
                              <Statistic title="AUC" value={fmt(item.auc)} />
                            </Col>
                            <Col span={6}>
                              <Statistic title="F1" value={fmt(item.f1)} />
                            </Col>
                            <Col span={6}>
                              <Statistic title="Precision" value={fmt(item.precision)} />
                            </Col>
                          </Row>
                        )}
                      </Card>
                    </Col>
                  ))}
                </Row>
              </>
            )}
          </Card>

          <Card title={`模型训练指标（共 ${data.models.length} 个）`} style={{ marginTop: 16 }}>
            <Table<ModelRow>
              size="small"
              rowKey="id"
              pagination={false}
              dataSource={data.models}
              columns={modelColumns}
              locale={{ emptyText: "该仓库还没有训练结果" }}
            />
          </Card>

          <Card title="预测分布" style={{ marginTop: 16 }}>
            <p>
              共 {data.predictions.total} 条：
              {Object.entries(data.predictions.by_level).map(([level, count]) => (
                <Tag key={level} style={{ marginLeft: 8 }}>
                  {level} {count}
                </Tag>
              ))}
            </p>
            <Table
              size="small"
              rowKey="feature_set"
              pagination={false}
              dataSource={data.features.by_set}
              columns={[
                { title: "特征集", dataIndex: "feature_set" },
                { title: "特征行数", dataIndex: "rows" },
                { title: "含语义向量", dataIndex: "with_semantic" },
              ]}
            />
          </Card>
        </>
      )}
    </PageFrame>
  );
}
