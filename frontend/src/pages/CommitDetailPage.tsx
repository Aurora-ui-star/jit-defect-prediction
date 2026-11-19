import { Alert, Button, Card, Progress, Segmented, Space, Table, Tag } from "antd";
import { useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import type { AttributionMethod } from "../api/commits";
import { fetchCommitDetail, fetchLocalization } from "../api/commits";
import { ERROR_CODES } from "../api/errors";
import type { CommitDetail, LocalizationResponse } from "../api/types";
import type { RiskLevel } from "../utils/risk";
import { PageFrame } from "../components/console/PageFrame";
import { WorkflowNext } from "../components/console/WorkflowNext";
import { SourceDiffViewer } from "../components/SourceDiffViewer";
import { SzzTracePanel } from "../components/SzzTracePanel";
import { RiskLevelTag } from "../components/RiskLevelTag";
import { ShapChart } from "../components/ShapChart";
import { StateHint } from "../components/StateHint";
import { TablePagination } from "../components/TablePagination";
import { goTo, useConsoleState } from "../state/consoleState";
import { RISK_COLOR } from "../theme/tokens";
import { FEATURE_META, formatFeatureValue } from "../utils/features";
import { formatAuthor, formatDateTime } from "../utils/format";

interface DetailError {
  code: string;
  message: string;
}

/**
 * 提交诊断页。
 *
 * 左侧回答“为什么危险”，右侧回答“有多危险”，底部给出完整的 14 维证据。
 * 风险因素同时展示贡献图和自然语言说明，避免评审员只看到一组抽象数字。
 */
export function CommitDetailPage() {
  const { commit: commitHash, repo: repositoryId } = useConsoleState();

  /**
   * 返回风险列表：只改 view，**不动 level / sort / page**。
   * 改造前这里会重建 URL，把筛选条件全丢掉，用户回到第 1 页全量——
   * 而评审员的实际动作就是「筛完、翻页、逐条点进去看、返回继续」。
   */
  const onBack = () => goTo({ view: "risks" });

  const [detail, setDetail] = useState<CommitDetail | null>(null);
  const [error, setError] = useState<DetailError | null>(null);
  const [loading, setLoading] = useState(true);

  /**
   * 所选 XAI 方法。切换只重拉详情，不整页转圈——顶部概率与特征证据与解释方法无关，
   * 反复闪烁反而让人以为换了提交。
   */
  const [method, setMethod] = useState<AttributionMethod>("shap");
  const [methodLoading, setMethodLoading] = useState(false);
  const loadedCommit = useRef<string | null>(null);

  // 行级定位是按需拉取的：一次提交可能有几百条变更行，不能拖慢详情首屏。
  const [localization, setLocalization] = useState<LocalizationResponse | null>(null);
  const [localizationLoading, setLocalizationLoading] = useState(false);
  const [localizationError, setLocalizationError] = useState<string | null>(null);
  const [localizationPage, setLocalizationPage] = useState(1);
  const [localizationPageSize, setLocalizationPageSize] = useState(10);

  // 换提交时清空上一条提交的定位结果；只换解释方法时应保留
  useEffect(() => {
    setLocalization(null);
    setLocalizationError(null);
    setLocalizationPage(1);
  }, [commitHash]);

  // 可疑代码行是详情页的核心证据，进入页面即自动定位，不再要求用户先点按钮。
  useEffect(() => {
    if (!detail) return;
    let cancelled = false;
    setLocalizationLoading(true);
    setLocalizationError(null);
    fetchLocalization(detail.commit_hash, repositoryId ?? undefined)
      .then((result) => {
        if (!cancelled) setLocalization(result);
      })
      .catch((cause) => {
        if (!cancelled) setLocalizationError(asApiError(cause).message);
      })
      .finally(() => {
        if (!cancelled) setLocalizationLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [detail, repositoryId]);

  useEffect(() => {
    let cancelled = false;
    // 地址栏只有 view=detail 而没有 commit（手改 URL 或旧链接）时，给出提示而不是拿 null 去请求
    if (commitHash === null) {
      setDetail(null);
      setLoading(false);
      setError({ code: "MISSING_COMMIT", message: "未指定要查看的提交，请从风险列表进入。" });
      return;
    }
    const sameCommit = loadedCommit.current === commitHash;
    loadedCommit.current = commitHash;
    if (sameCommit) setMethodLoading(true);
    else setLoading(true);
    setError(null);

    fetchCommitDetail(commitHash, method)
      .then((result) => {
        if (!cancelled) setDetail(result);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const apiError = asApiError(cause);
        setDetail(null);
        setError({ code: String(apiError.code), message: apiError.message });
      })
      .finally(() => {
        if (cancelled) return;
        setLoading(false);
        setMethodLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [commitHash, method]);

  const handleLocalize = async () => {
    if (commitHash === null) return;
    setLocalizationLoading(true);
    setLocalizationError(null);
    try {
      setLocalization(await fetchLocalization(commitHash, repositoryId ?? undefined));
    } catch (cause) {
      setLocalizationError(asApiError(cause).message);
    } finally {
      setLocalizationLoading(false);
    }
  };

  const notFound = error?.code === ERROR_CODES.COMMIT_NOT_FOUND;
  const riskColor = detail ? RISK_COLOR[detail.risk_level] : RISK_COLOR.LOW;
  const probability = detail ? Math.round(detail.risk_probability * 100) : 0;
  const localizationLines = localization?.lines ?? [];
  const localizationTotal = localizationLines.length;
  const visibleLocalizationLines = localizationLines.slice(
    (localizationPage - 1) * localizationPageSize,
    localizationPage * localizationPageSize,
  );

  return (
    <PageFrame
      eyebrow="提交诊断"
      title="提交详情"
      description="查看单次提交的风险结论、14 维特征证据、SZZ 溯源与可定位源码。"
      actions={
        <Button className="soft-button" onClick={onBack}>
          返回列表
        </Button>
      }
    >

      {loading && <StateHint kind="loading" message="正在加载提交详情…" />}

      {!loading && error && (
        <Alert
          type="error"
          showIcon
          message={
            notFound
              ? `未找到该提交（${error.code}）：${error.message}`
              : `加载失败：${error.message}`
          }
        />
      )}

      {!loading && !error && detail && (
        <div className="page-stack detail-page">
          <section className="detail-hero">
            <div className="detail-hero-main">
              <span className="detail-kicker">COMMIT UNDER REVIEW</span>
              <div className="detail-hash-row">
                <code className="commit-hash detail-commit-hash">{detail.commit_hash}</code>
                <RiskLevelTag level={detail.risk_level} />
              </div>
              <p className="detail-hero-copy">
                该提交被模型判定为
                <strong style={{ color: riskColor }}>{probability}%</strong>
                的缺陷引入概率。建议结合下方风险因素与特征证据确定审查优先级。
              </p>
              {(detail.author ||
                detail.committed_at ||
                detail.files_changed !== undefined) && (
                <div className="detail-meta-row">
                  {detail.author && (
                    <span>
                      <em>作者</em>
                      {formatAuthor(detail.author)}
                    </span>
                  )}
                  {detail.committed_at && (
                    <span>
                      <em>提交时间</em>
                      {formatDateTime(detail.committed_at)}
                    </span>
                  )}
                  {detail.files_changed !== undefined && (
                    <span>
                      <em>改动规模</em>
                      +{detail.lines_added ?? 0} / −{detail.lines_deleted ?? 0} ·{" "}
                      {detail.files_changed} 个文件
                    </span>
                  )}
                </div>
              )}
              <div className="detail-hero-hint">
                <span>审查建议</span>
                <strong>
                  {detail.risk_level === "HIGH" ? "优先审查" : "常规审查"}
                </strong>
                <p>
                  {detail.risk_level === "HIGH"
                    ? "先核对贡献最高的风险因素，再结合可疑代码行确认是否引入缺陷。"
                    : "重点确认归因最高的两三个因素；未发现异常时可按常规流程放行。"}
                </p>
              </div>
            </div>

            <div className="detail-score" style={{ color: riskColor }}>
              <span className="detail-score-kicker">DEFECT PROBABILITY</span>
              <strong>
                {probability}
                <span>%</span>
              </strong>
              <RiskLevelTag level={detail.risk_level} />
              <Progress
                percent={probability}
                strokeColor={riskColor}
                showInfo={false}
                size={["100%", 6]}
                style={{ marginTop: 12 }}
              />
              <div className="threshold-list">
                <div>
                  <span className="threshold-dot threshold-dot-high" />
                  <span>有缺陷</span>
                  <strong>≥ 50%</strong>
                </div>
                <div>
                  <span className="threshold-dot threshold-dot-low" />
                  <span>无缺陷</span>
                  <strong>&lt; 50%</strong>
                </div>
              </div>
            </div>
          </section>

          <div className="detail-content-grid">
            <div className="detail-column">
              <Card
                title="风险因素归因"
                className="panel-card"
                extra={<span className="panel-kicker">{method.toUpperCase()}</span>}
              >
                <div className="xai-switch">
                  <Segmented<AttributionMethod>
                    value={method}
                    onChange={setMethod}
                    disabled={methodLoading}
                    options={[
                      { label: "SHAP", value: "shap" },
                      { label: "LIME", value: "lime" },
                    ]}
                  />
                  <span className="muted">
                    SHAP 反映相对训练基准的全局贡献；LIME 用局部线性代理近似本次预测。
                  </span>
                </div>

                <ShapChart factors={detail.top_factors} />

                {detail.top_factors.length > 0 && (
                  <div className="reason-list" aria-label="风险因素自然语言说明">
                    {detail.top_factors.slice(0, 5).map((factor, index) => (
                      <div className="reason-item" key={`${factor.feature}-${index}`}>
                        <span className="reason-index">{String(index + 1).padStart(2, "0")}</span>
                        <div>
                          <strong>{factor.feature}</strong>
                          <p>{factor.description}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card
                title="修复建议"
                className="panel-card"
                extra={<span className="panel-kicker">FIX</span>}
              >
                {detail.fix_suggestions && detail.fix_suggestions.length > 0 ? (
                  <>
                    <p className="muted" style={{ marginBottom: 12 }}>
                      {detail.fix_suggestion_disclaimer}
                    </p>
                    <div className="reason-list">
                      {detail.fix_suggestions.map((item, index) => (
                        <div className="reason-item" key={`${item.suggestion}-${index}`}>
                          <span className="reason-index">
                            {String(index + 1).padStart(2, "0")}
                          </span>
                          <div>
                            <p>{item.suggestion}</p>
                            <Space size={4} wrap>
                              {item.risk_factors.map((factor) => (
                                <Tag key={factor} color="volcano">
                                  {factor}
                                </Tag>
                              ))}
                            </Space>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <Alert
                    type="info"
                    showIcon
                    message={detail.fix_suggestion_note ?? "该提交暂无修复建议"}
                  />
                )}
              </Card>

              <Card
                title="Kamei 14 维特征明细"
                className="panel-card feature-panel"
                extra={<span className="panel-kicker">MODEL INPUT</span>}
              >
                <div className="feature-groups">
                  {[
                    { title: "规模与分散度", items: FEATURE_META.slice(0, 7) },
                    { title: "历史与经验", items: FEATURE_META.slice(7) },
                  ].map((group) => (
                    <section className="feature-group" key={group.title}>
                      <h3 className="feature-group-title">
                        {group.title}
                        <span>{group.items.length} 项</span>
                      </h3>
                      <div className="feature-list">
                        {group.items.map((meta) => (
                          <div className="feature-item" key={meta.key}>
                            <div className="feature-item-head">
                              <code>{meta.short}</code>
                              <span>{meta.name}</span>
                              <strong>
                                {formatFeatureValue(
                                  detail.features?.[meta.key],
                                  meta.kind,
                                )}
                              </strong>
                            </div>
                            <p>{meta.desc}</p>
                          </div>
                        ))}
                      </div>
                    </section>
                  ))}
                </div>
              </Card>
            </div>

            <aside className="detail-column detail-column-side">
              <Card
                title="SZZ 标注溯源"
                className="panel-card"
                extra={<span className="panel-kicker">LABEL</span>}
              >
                <SzzTracePanel
                  commitHash={detail.commit_hash}
                  repositoryId={repositoryId ?? undefined}
                />
              </Card>

              <Card title="如何阅读" className="panel-card guidance-card">
                <p>
                  先看风险因素的自然语言说明，再对照 14 维特征确认改动规模、
                  历史上下文与作者经验。风险概率是排序信号，不替代人工审查。
                </p>
              </Card>
            </aside>
          </div>

          <Card
            title="可疑代码行定位"
            className="panel-card"
          >
            <p className="muted">
              {localization?.note ??
                "可疑度由风险归因分摊得到，仅作评审优先级提示，不代表该行存在缺陷。"}
            </p>

            {localizationError && (
              <Alert
                type="error"
                showIcon
                message={`定位失败：${localizationError}`}
                action={
                  <Button size="small" onClick={() => void handleLocalize()}>
                    重试
                  </Button>
                }
              />
            )}

            {localizationLoading && (
              <StateHint kind="loading" message="正在定位可疑代码行…" />
            )}

            {localization && !localization.available && (
              <Alert type="warning" showIcon message={localization.reason ?? "该提交无法定位"} />
            )}

            {localization?.available && (
              <>
              <Table
                rowKey={(row) => `${row.file}:${row.line}`}
                size="small"
                dataSource={visibleLocalizationLines}
                pagination={false}
                columns={[
                  { title: "文件", dataIndex: "file" },
                  { title: "行号", dataIndex: "line", width: 100, align: "center" },
                  {
                    title: "可疑度",
                    dataIndex: "score",
                    width: 120,
                    align: "right",
                    className: "num-cell",
                    render: (value: number) => value.toFixed(2),
                  },
                  {
                    title: "等级",
                    dataIndex: "level",
                    width: 100,
                    align: "center",
                    render: (value: RiskLevel) => <RiskLevelTag level={value} kind="suspicion" />,
                  },
                  {
                    title: "可疑理由",
                    dataIndex: "reason",
                    render: (value: string | null | undefined) => value || "—",
                  },
                ]}
              />
              <TablePagination
                page={localizationPage}
                size={localizationPageSize}
                total={localizationTotal}
                onChangePage={setLocalizationPage}
                onChangeSize={(next) => {
                  setLocalizationPageSize(next);
                  setLocalizationPage(1);
                }}
              />
              </>
            )}

            <div className="source-evidence">
              <h3 className="source-evidence-title">源码证据与行级高亮</h3>
              <SourceDiffViewer
                commitHash={detail.commit_hash}
                repositoryId={repositoryId ?? undefined}
                localization={localization}
              />
            </div>

          </Card>

          <WorkflowNext
            step="07 · 风险审查"
            title="完成本提交审查后返回队列"
            description="风险概率、SHAP 归因和行级定位用于安排审查顺序，最终结论仍由人工判断；返回列表时会保留原筛选、排序和页码。"
            actions={
              <>
                <Button type="primary" onClick={onBack}>
                  返回风险列表
                </Button>
                <Button className="soft-button" onClick={() => goTo({ view: "dashboard" })}>
                  查看质量趋势
                </Button>
              </>
            }
          />
        </div>
      )}
    </PageFrame>
  );
}
