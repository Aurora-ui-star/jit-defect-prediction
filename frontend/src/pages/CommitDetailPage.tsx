import { Alert, Button, Card, Modal, Progress, Segmented, Space, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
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
import { HelpTip, LabelWithTip } from "../components/HelpTip";
import { ShapChart } from "../components/ShapChart";
import { StateHint } from "../components/StateHint";
import { goTo, useConsoleState } from "../state/consoleState";
import { DEMO_COMMIT_DETAIL, DEMO_LOCALIZATION } from "../demo/mockConsoleData";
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
  const { commit: commitHash, repo: repositoryId, demo } = useConsoleState();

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
  const [semanticOpen, setSemanticOpen] = useState(false);

  // 换提交时清空上一条提交的定位结果；只换解释方法时应保留
  useEffect(() => {
    setLocalization(null);
    setLocalizationError(null);
  }, [commitHash]);

  useEffect(() => {
    let cancelled = false;
    if (demo) {
      setDetail(DEMO_COMMIT_DETAIL);
      setError(null);
      setLoading(false);
      setMethodLoading(false);
      setLocalization(DEMO_LOCALIZATION);
      setLocalizationError(null);
      return;
    }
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
  }, [commitHash, method, demo]);

  const handleLocalize = async () => {
    if (commitHash === null) return;
    if (demo) {
      setLocalization(DEMO_LOCALIZATION);
      setLocalizationError(null);
      return;
    }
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

  // 进入详情后自动加载可疑代码行，按钮仅作为失败后的重试入口。
  const localizedCommit = useRef<string | null>(null);
  useEffect(() => {
    if (!detail) return;
    if (localizedCommit.current === detail.commit_hash) return;
    localizedCommit.current = detail.commit_hash;
    void handleLocalize();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail]);

  const notFound = error?.code === ERROR_CODES.COMMIT_NOT_FOUND;
  const riskColor = detail ? RISK_COLOR[detail.risk_level] : RISK_COLOR.LOW;
  const probability = detail ? Math.round(detail.risk_probability * 100) : 0;
  const detailFeatureSet = detail?.feature_set ?? "kamei14";
  const usesExpert = detailFeatureSet !== "semantic";
  const usesSemantic = detailFeatureSet !== "kamei14";

  /** Kamei 14 维表：特征 / 含义 / 本次取值 */
  const featureColumns: ColumnsType<(typeof FEATURE_META)[number]> = [
    {
      title: "特征",
      dataIndex: "short",
      width: "22%",
      render: (short: string, meta) => (
        <span className="feature-name-cell">
          <span className="feature-short">{short}</span>
          <span className="feature-cn">{meta.name}</span>
        </span>
      ),
    },
    { title: "含义", dataIndex: "desc", align: "center" as const },
    {
      title: "本次取值",
      key: "value",
      width: "16%",
      align: "right",
      className: "num-cell",
      render: (_, meta) => formatFeatureValue(detail?.features?.[meta.key], meta.kind),
    },
  ];

  return (
    <PageFrame
      eyebrow="提交诊断"
      title="提交详情"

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
            </div>

            <div className="detail-score" style={{ color: riskColor }}>
              <strong>
                {probability}
                <span>%</span>
              </strong>
              <RiskLevelTag level={detail.risk_level} />
            </div>
          </section>

          <div className="detail-content-grid">
            <div className="detail-column">
              <Card
                title={
                  <LabelWithTip label="风险因素归因" title="什么是归因，为什么会是空的">
                    <p>
                      归因回答一个问题：<strong>模型凭什么给这条提交打了这个分数</strong>。
                      做法是把 14 维特征按对本次判断的影响大小排序，越靠前说明这条特征把分数推得越高。
                    </p>
                    <p>两种方法可选，结论通常相近：</p>
                    <ul>
                      <li>
                        <strong>SHAP</strong>：按博弈论分摊每个特征的贡献，稳定、可加；
                      </li>
                      <li>
                        <strong>LIME</strong>：在样本附近做局部近似，更贴近单条判断。
                      </li>
                    </ul>
                    <p>
                      <strong>看到空白通常不是出错</strong>：这批预测如果在归因功能上线
                      <em>之前</em>就跑完了，库里没存归因数据。到预测页用该模型重跑一次预测就能补上。
                    </p>
                  </LabelWithTip>
                }
                extra={
                  <Segmented<AttributionMethod>
                    value={method}
                    onChange={setMethod}
                    disabled={methodLoading}
                    options={[
                      { label: "SHAP", value: "shap" },
                      { label: "LIME", value: "lime" },
                    ]}
                  />
                }
              >
                <ShapChart factors={detail.top_factors} />

                {detail.top_factors.length === 0 && (
                  <Alert
                    type="info"
                    showIcon
                    message="这条提交没有归因数据"
                    description={
                      <span>
                        常见原因有两个：这批预测在归因功能上线前就已经跑完了，库里没有存归因；
                        或者用的是不支持归因的模型。到「预测」页用当前模型重新预测一次，
                        归因与修复建议会一起补上。
                      </span>
                    }
                  />
                )}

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
                    description={
                      <span>
                        修复建议是根据风险归因生成的：没有归因就没有建议。
                        若这一栏与上面的归因同时为空，通常是同一原因——重新预测一次即可。
                      </span>
                    }
                  />
                )}
              </Card>

              {usesExpert && (
                <Card
                  title="Kamei 14 维特征明细"
                  className="panel-card feature-panel"
                >
                  <Table
                    rowKey="key"
                    columns={featureColumns}
                    dataSource={[...FEATURE_META]}
                    pagination={false}
                    size="small"
                  />
                </Card>
              )}

              {usesSemantic && (
                <Card
                  title="代码语义向量"
                  className="panel-card feature-panel"
                >
                  <Space wrap>
                    <span className="muted">
                      模型口径：{detailFeatureSet}
                      {usesExpert ? "（组合）" : ""}
                    </span>
                    <Button
                      className="soft-button"
                      onClick={() => setSemanticOpen(true)}
                    >
                      查看语义向量（{detail.semantic_vector?.length ?? 0} 维）
                    </Button>
                  </Space>
                </Card>
              )}
            </div>

            <aside className="detail-column detail-column-side">
              <Card
                title="风险结论"
                className="panel-card verdict-card"
              >
                <div className="verdict-score" style={{ color: riskColor }}>
                  {probability}
                  <span className="verdict-unit">%</span>
                </div>
                <div className="verdict-level">
                  <RiskLevelTag level={detail.risk_level} />
                </div>
                <Progress
                  percent={probability}
                  strokeColor={riskColor}
                  showInfo={false}
                  size={["100%", 8]}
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
              </Card>

              <Card
                title={
                  <LabelWithTip label="SZZ 标注溯源" title="这一栏在说什么">
                    <p>
                      这条提交被判为缺陷提交，依据来自<strong>SZZ 算法回溯</strong>，不是人工逐条标注：
                    </p>
                    <ol>
                      <li>先找出修复过某次缺陷的提交，提交说明里通常含 fix、bug 这类关键词；</li>
                      <li>看这次修复改了哪几行代码；</li>
                      <li>用 <code>git blame</code> 追溯这几行最初是谁、在哪次提交里写下的。</li>
                    </ol>
                    <p>最初写下问题代码的那次提交，记为缺陷引入提交。</p>
                    <p>
                      这一栏列出的是第 1 步找到的<strong>修复提交</strong>。
                      <strong>看不到内容</strong>常见于三种情况：这条提交没被判为缺陷引入、
                      该提交还没标注、历史里找不到对应的修复提交。
                    </p>
                  </LabelWithTip>
                }
                className="panel-card"
              >
                <SzzTracePanel
                  commitHash={detail.commit_hash}
                  repositoryId={repositoryId ?? undefined}
                  demo={demo}
                />
              </Card>

            </aside>
          </div>

          <Card
            title={
              <LabelWithTip label="可疑代码行定位" title="这一栏是怎么算出来的">
                <p>
                  模型判出这条提交可能有缺陷之后，还要回答<strong>哪几行最可疑</strong>。
                  评审员没法把整个 diff 逐行读一遍。
                </p>
                <p>做法是把改动过的每一行单独拿出来，连同所在文件的历史特征重新打分，得到一个 0 到 1 的可疑度：</p>
                <ul>
                  <li>
                    <strong>可疑度</strong>：这一行单独作为一次改动时，被判为缺陷的概率；
                  </li>
                  <li>
                    <strong>等级</strong>：按可疑度分档，只用于快速扫读，不改变排序；
                  </li>
                  <li>
                    <strong>可疑理由</strong>：这一行在哪些特征上偏离常态，例如文件很大、改动很散。
                  </li>
                </ul>
                <p>
                  它反映的是<strong>相对排序</strong>，不是绝对结论。可疑度高说明这一行值得先看，
                  不代表一定有 bug。
                </p>
              </LabelWithTip>
            }
            className="panel-card"
            extra={localizationError ? (
              <Button size="small" onClick={() => void handleLocalize()} loading={localizationLoading}>
                重试
              </Button>
            ) : undefined}
          >
            {localizationError && (
              <Alert type="error" showIcon message={`定位失败：${localizationError}`} />
            )}

            {localization && !localization.available && (
              <Alert type="warning" showIcon message={localization.reason ?? "该提交无法定位"} />
            )}

            {localization?.available && (
              <Table
                rowKey={(row) => `${row.file}:${row.line}`}
                size="small"
                dataSource={localization.lines}
                pagination={localization.lines.length > 10 ? { pageSize: 10 } : false}
                tableLayout="fixed"
                columns={[
                  {
                    title: "文件",
                    dataIndex: "file",
                    width: 200,
                    ellipsis: true,
                  },
                  { title: "行号", dataIndex: "line", width: 80, align: "center" },
                  {
                    title: (
                      <span className="feature-col-head">
                        可疑度
                        <HelpTip title="可疑度怎么用">
                          <p>取值 0 到 1，表示这一行单独拿出来被判为缺陷引入的概率。</p>
                          <p>它的主要用途是<strong>排序</strong>：从高到低看，前几行通常就能发现问题。</p>
                          <p>不要当成准确率理解。0.6 不代表这条改动有六成概率真的存在缺陷。</p>
                        </HelpTip>
                      </span>
                    ),
                    dataIndex: "score",
                    width: 104,
                    align: "right",
                    className: "num-cell",
                    render: (value: number) => value.toFixed(2),
                  },
                  {
                    title: (
                      <span className="feature-col-head">
                        等级
                        <HelpTip title="等级怎么划分">
                          <p>按可疑度分三档，只用于扫读时快速分辨轻重：</p>
                          <ul>
                            <li>
                              <strong>高风险</strong>：可疑度不低于 0.5，建议优先看；
                            </li>
                            <li>
                              <strong>中风险</strong>：0.3 到 0.5，值得扫一眼；
                            </li>
                            <li>
                              <strong>低风险</strong>：低于 0.3，通常可以跳过。
                            </li>
                          </ul>
                          <p>分档阈值跟全局缺陷阈值保持一致，可在模型评估与管理页调整。</p>
                        </HelpTip>
                      </span>
                    ),
                    dataIndex: "level",
                    width: 96,
                    align: "center",
                    render: (value: RiskLevel) => <RiskLevelTag level={value} kind="suspicion" />,
                  },
                  {
                    title: "可疑理由",
                    dataIndex: "reason",
                    // 理由是一句中文长句，之前没有换行/省略约束，长句子直接把表格撑出容器。
                    // 这里用 ellipsis + title：默认单行截断，悬停看全文。
                    ellipsis: { showTitle: true },
                    render: (value: string | null | undefined) => (
                      <span className="localization-reason">{value || "—"}</span>
                    ),
                  },
                ]}
              />
            )}

            <div className="source-evidence">
              <h3 className="source-evidence-title">源码证据与行级高亮</h3>
              <SourceDiffViewer
                commitHash={detail.commit_hash}
                repositoryId={repositoryId ?? undefined}
                localization={localization}
                demo={demo}
              />
            </div>

          </Card>

          <WorkflowNext
            step="07 · 风险审查"
            title="完成本提交审查后返回队列"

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
          <Modal
            open={semanticOpen}
            title={`代码语义向量 · ${detail.commit_hash.slice(0, 10)}`}
            footer={null}
            width={720}
            onCancel={() => setSemanticOpen(false)}
          >
            {detail.semantic_vector && detail.semantic_vector.length > 0 ? (
              <div className="semantic-vector-grid" aria-label="代码语义向量">
                {detail.semantic_vector.map((value, index) => (
                  <span key={`s${index}`} className="semantic-vector-item">
                    <code>s{index}</code>
                    <strong>{value.toFixed(4)}</strong>
                  </span>
                ))}
              </div>
            ) : (
              <p className="muted">该提交没有语义向量。</p>
            )}
          </Modal>
        </div>
      )}
    </PageFrame>
  );
}
