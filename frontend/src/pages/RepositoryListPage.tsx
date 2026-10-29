import { App as AntApp, Button, Card } from "antd";
import { useCallback, useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import { ERROR_CODES } from "../api/errors";
import { createRepository, deleteRepository, fetchRepositories } from "../api/repositories";
import type { Repository } from "../api/types";
import { PageHeading } from "../components/PageHeading";
import { RepositoryForm } from "../components/RepositoryForm";
import { RepositoryTable } from "../components/RepositoryTable";
import { StateHint } from "../components/StateHint";
import {
  POLL_INTERVAL_MS,
  hasPendingRepositories,
  isFormValid,
  parseMaxCommits,
  repoSlug,
  removalSummary,
  validateRepositoryForm,
} from "../utils/repositories";
import type { RepositoryFormErrors } from "../utils/repositories";

interface RepositoryListPageProps {
  /** 点击已完成的仓库时回调，进入其风险列表 */
  onOpenRiskList: (repositoryId: number) => void;
  /**
   * 点击「高风险提交」数字时回调，进入该仓库的风险列表并只筛高风险。
   *
   * 那个红数字是全页最想被点的地方，此前只是个死数字——
   * 用户看到「223」的第一反应就是「是哪 223 条」。
   */
  onOpenHighRisk?: (repositoryId: number) => void;
  /**
   * 仓库被移除后的回调。
   *
   * 上层用它处理「被删的正是当前选中仓库」：不通知的话，`repositoryId` 会继续
   * 指向一个已不存在的仓库，切到风险提交页就只能看到一个 404 错误。
   */
  onRepositoryRemoved?: (repositoryId: number) => void;
}

/** 把后端错误码映射为表单字段级提示；无对应字段时返回空对象。 */
function toFieldErrors(code: string, message: string): RepositoryFormErrors {
  switch (code) {
    case ERROR_CODES.INVALID_URL:
      return { url: message };
    case ERROR_CODES.MAX_COMMITS_OUT_OF_RANGE:
      return { max_commits: message };
    default:
      return {};
  }
}

/**
 * 仓库管理页（任务 8.1）。
 *
 * 提供仓库接入表单与仓库列表，并在存在未完成仓库时轮询进度——
 * 让评审员能看到解析从 QUEUED 经 RUNNING 走到 DONE，而不是刷新页面等结果。
 */
export function RepositoryListPage({
  onOpenRiskList,
  onOpenHighRisk,
  onRepositoryRemoved,
}: RepositoryListPageProps) {
  const { message, modal } = AntApp.useApp();
  const [items, setItems] = useState<Repository[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<RepositoryFormErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);

  /** 记住组件是否已卸载，避免轮询在卸载后回写状态。 */
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
    };
  }, []);

  /** 拉取一次列表；silent 为 true 时不显示加载态（轮询用）。 */
  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const page = await fetchRepositories();
      if (!aliveRef.current) return;
      setItems(page.items);
      setLoadError(null);
    } catch (cause: unknown) {
      if (!aliveRef.current) return;
      setLoadError(asApiError(cause).message);
    } finally {
      if (aliveRef.current && !silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // 进度轮询：有未完成仓库时定时刷新，全部进入终态后自动停止。
  // 依赖 items 本身，状态变化会重建定时器；用 silent 拉取避免轮询期间闪烁加载态。
  useEffect(() => {
    if (!hasPendingRepositories(items)) return;

    const timer = window.setInterval(() => {
      void load(true);
    }, POLL_INTERVAL_MS);

    return () => window.clearInterval(timer);
  }, [items, load]);

  const handleSubmit = async (input: { url: string; maxCommits: string }) => {
    setSubmitError(null);

    const errors = validateRepositoryForm(input);
    setFieldErrors(errors);
    if (!isFormValid(errors)) return;

    setSubmitting(true);
    try {
      await createRepository({
        url: input.url.trim(),
        max_commits: parseMaxCommits(input.maxCommits),
      });
      if (!aliveRef.current) return;
      // 不把新仓库插入本地列表，直接重新拉取以拿到后端的初始状态
      await load();
    } catch (cause: unknown) {
      if (!aliveRef.current) return;
      const apiError = asApiError(cause);
      const mapped = toFieldErrors(String(apiError.code), apiError.message);
      if (Object.keys(mapped).length > 0) {
        setFieldErrors(mapped);
      } else {
        setSubmitError(apiError.message);
      }
    } finally {
      if (aliveRef.current) setSubmitting(false);
    }
  };

  /**
   * 重新分析某个仓库。
   *
   * 复用 API-01：后端对「已存在且非运行中」的仓库是复用记录并重新排队
   * （reused=True），语义正好等于「同步 / 重新连接」，无需新增接口。
   * 运行中的仓库后端会返回 REPO_ALREADY_ANALYZING，这里静默忽略即可——
   * 它本来就已经在队列里了。
   */
  const handleResync = async (repositoryId: number) => {
    const target = items.find((repo) => repo.id === repositoryId);
    if (!target) return;
    try {
      await createRepository({ url: target.url, max_commits: target.max_commits });
      await load(true);
    } catch (cause) {
      const apiError = asApiError(cause);
      if (apiError.code === ERROR_CODES.REPO_ALREADY_ANALYZING) return;
      setSubmitError(apiError.message);
    }
  };

  /**
   * 移除某个仓库：先二次确认，再删除，最后刷新列表。
   *
   * 确认框里给出**具体数字**而不是一句「确定要删除吗」：这是不可逆操作，
   * 用户需要知道自己正在删掉 600 条提交还是 0 条。
   */
  const handleRemove = (repo: Repository) => {
    modal.confirm({
      title: `移除仓库 ${repoSlug(repo.url)}？`,
      content: (
        <div className="remove-confirm">
          <p className="remove-confirm-path">{repo.url}</p>
          <p>
            该操作不可撤销，将删除该仓库的
            <strong>{repo.commits.toLocaleString()} 条提交</strong>
            {repo.high_risk_commits > 0 && (
              <>
                （其中
                <strong>{repo.high_risk_commits.toLocaleString()} 条高风险</strong>）
              </>
            )}
            及其特征与预测结果。
          </p>
          <p className="remove-confirm-hint">
            若只是暂时不想看它，建议保留——重新接入需要再次完整解析。
          </p>
        </div>
      ),
      okText: "确认移除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      // 返回 Promise 让按钮进入 loading；异常在内部消化掉：
      // 抛出去会让 antd 保持弹窗打开，而失败原因用 message 已经说清了。
      onOk: async () => {
        try {
          const result = await deleteRepository(repo.id);
          if (!aliveRef.current) return;
          message.success(`已移除 ${repoSlug(result.url)}，${removalSummary(result.removed)}`);
          onRepositoryRemoved?.(result.repository_id);
          await load(true);
        } catch (cause: unknown) {
          if (!aliveRef.current) return;
          const apiError = asApiError(cause);
          // 状态在点击瞬间变成 RUNNING 时后端会拒绝：这不是错误操作，
          // 给「分析刚启动」的提示比抛一个 409 更有用。
          if (apiError.code === ERROR_CODES.REPO_ALREADY_ANALYZING) {
            message.warning("该仓库刚开始分析，请等本次分析结束后再移除");
          } else {
            message.error(`移除失败：${apiError.message}`);
          }
          // 无论如何都刷新一次，让界面上显示的状态回到后端真实值
          await load(true);
        }
      },
    });
  };

  const pendingCount = items.filter(
    (repo) => repo.status === "QUEUED" || repo.status === "RUNNING",
  ).length;
  const readyCount = items.filter((repo) => repo.status === "DONE").length;
  const totalCommits = items.reduce((sum, repo) => sum + repo.commits, 0);
  const totalHighRisk = items.reduce((sum, repo) => sum + repo.high_risk_commits, 0);

  return (
    <>
      <PageHeading
        eyebrow="接入与分析"
        title="仓库管理"
        description="接入公开 Git 仓库，系统会解析提交历史并评估每次提交的缺陷引入风险。"
        extra={
          <div className="heading-action-group">
            {items.length > 0 && (
              <span className="heading-status" role="status">
                {pendingCount > 0
                  ? `${pendingCount} 个解析中 · 每 ${POLL_INTERVAL_MS / 1000} 秒自动刷新`
                  : "分析任务已全部结束"}
              </span>
            )}
            <Button className="soft-button" onClick={() => void load()} disabled={loading}>
              刷新列表
            </Button>
          </div>
        }
      />

      {items.length > 0 && (
        <div className="overview-grid">
          <div className="overview-card">
            <span className="overview-label">接入总数</span>
            <strong>{items.length}</strong>
            <span className="overview-note">个代码仓库</span>
          </div>
          <div className="overview-card">
            <span className="overview-label">就绪仓库</span>
            <strong>{readyCount}</strong>
            <span className="overview-note">{totalCommits.toLocaleString()} 条提交已解析</span>
          </div>
          <div className="overview-card overview-card--danger">
            <span className="overview-label">高风险提交</span>
            <strong>{totalHighRisk}</strong>
            <span className="overview-note">建议优先安排评审</span>
          </div>
        </div>
      )}

      <Card className="repo-form-card panel-card intake-card">
        <div className="intake-head">
          <div>
            <span className="section-kicker">新建分析任务</span>
            <h2>接入一个仓库</h2>
            <p>提交公开 GitHub 仓库地址，后台会排队完成克隆、解析与风险评估。</p>
          </div>
          <span className="intake-badge">PUBLIC GIT</span>
        </div>
        <RepositoryForm
          submitting={submitting}
          onSubmit={(input) => {
            void handleSubmit(input);
          }}
          serverErrors={fieldErrors}
          errorMessage={submitError}
        />
      </Card>

      <Card
        title="已接入仓库"
        className="repo-list-card panel-card"
        extra={
          items.length > 0 ? <span className="panel-kicker">共 {items.length} 个</span> : undefined
        }
      >
        {loading && <StateHint kind="loading" message="正在加载仓库列表…" />}

        {!loading && loadError && (
          <StateHint
            kind="error"
            message={`加载失败：${loadError}`}
            action={
              <Button type="primary" onClick={() => void load()}>
                重新加载
              </Button>
            }
          />
        )}

        {!loading && !loadError && items.length === 0 && (
          <StateHint
            kind="empty"
            message="还没有接入任何仓库。在上方填写公开仓库地址，即可开始首次分析。"
          />
        )}

        {!loading && !loadError && items.length > 0 && (
          <RepositoryTable
            items={items}
            onOpenRiskList={onOpenRiskList}
            onOpenHighRisk={onOpenHighRisk}
            onResync={(id) => {
              void handleResync(id);
            }}
            onRemove={handleRemove}
          />
        )}
      </Card>
    </>
  );
}
