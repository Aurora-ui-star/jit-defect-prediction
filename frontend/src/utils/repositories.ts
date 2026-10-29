/** 仓库管理页的视图逻辑：状态标签、进度判定与接入表单校验。纯函数，便于单测。 */

import type { RepoStatus } from "../api/types";

/** 各状态的中文标签。 */
export const REPO_STATUS_LABELS: Record<RepoStatus, string> = {
  QUEUED: "排队中",
  RUNNING: "解析中",
  DONE: "已完成",
  FAILED: "失败",
};

/**
 * 状态对应的样式类名。
 * RUNNING 复用 tag-medium（进行中，需等待），DONE 复用 tag-low（正常完成），
 * FAILED 复用 tag-high（异常，需关注）。
 */
export const REPO_STATUS_CLASS: Record<RepoStatus, string> = {
  QUEUED: "tag-queued",
  RUNNING: "tag-medium",
  DONE: "tag-low",
  FAILED: "tag-high",
};

/** 尚未进入终态的状态；处于这些状态时页面需要继续轮询。 */
const PENDING_STATUSES: readonly RepoStatus[] = ["QUEUED", "RUNNING"];

/** 判断单个状态是否仍在处理中。 */
export function isPendingStatus(status: RepoStatus): boolean {
  return PENDING_STATUSES.includes(status);
}

/**
 * 判断列表中是否还有未完成的仓库。
 *
 * 只要存在一个未完成项就应继续轮询；全部进入终态（DONE / FAILED）后应停止，
 * 否则会一直空转请求后端。
 */
export function hasPendingRepositories(items: readonly { status: RepoStatus }[]): boolean {
  return items.some((item) => isPendingStatus(item.status));
}

/** 接入表单的字段级错误；为空对象表示校验通过。 */
export interface RepositoryFormErrors {
  url?: string;
  max_commits?: string;
}

/** max_commits 的合法区间与默认值，与《产品设计文档》2.3 的参数约束一致。 */
export const MAX_COMMITS_RANGE = { min: 100, max: 10000, defaultValue: 2000 } as const;

/** URL 允许的最大长度，与后端 `repository.url` 的列长一致。 */
export const URL_MAX_LENGTH = 255;

/**
 * 校验接入表单。
 *
 * 前端做与后端一致的约束校验，只是为了更快给出反馈；后端仍会再校验一次，
 * 两者不一致时以后端为准。
 */
export function validateRepositoryForm(input: {
  url: string;
  maxCommits: string;
}): RepositoryFormErrors {
  const errors: RepositoryFormErrors = {};

  const url = input.url.trim();
  if (!url) {
    errors.url = "请填写仓库地址";
  } else if (url.length > URL_MAX_LENGTH) {
    errors.url = `仓库地址长度不能超过 ${URL_MAX_LENGTH} 个字符`;
  } else if (!/^https?:\/\//i.test(url)) {
    errors.url = "仓库地址需以 http:// 或 https:// 开头";
  }

  const text = input.maxCommits.trim();
  if (text !== "") {
    // 用 Number 而非 parseInt：parseInt("12abc") 会得到 12，把非法输入当合法
    const value = Number(text);
    if (!Number.isFinite(value) || !Number.isInteger(value)) {
      errors.max_commits = "提交数上限需为整数";
    } else if (value < MAX_COMMITS_RANGE.min || value > MAX_COMMITS_RANGE.max) {
      errors.max_commits = `提交数上限需在 ${MAX_COMMITS_RANGE.min}–${MAX_COMMITS_RANGE.max} 之间`;
    }
  }

  return errors;
}

/** 表单校验是否通过。 */
export function isFormValid(errors: RepositoryFormErrors): boolean {
  return Object.keys(errors).length === 0;
}

/**
 * 把输入框文本转为请求体的 max_commits。
 *
 * 留空表示不指定，交由后端使用默认值——传 undefined 而不是默认值数字，
 * 避免前端把后端的默认值写死。
 */
export function parseMaxCommits(text: string): number | undefined {
  const trimmed = text.trim();
  if (trimmed === "") return undefined;
  const value = Number(trimmed);
  return Number.isInteger(value) ? value : undefined;
}

/** 轮询间隔（毫秒）。 */
export const POLL_INTERVAL_MS = 2000;

/**
 * 从仓库地址里取出 `owner/name`，作为主名称显示。
 *
 * 表格与删除确认弹窗都要用它，所以放在工具层而不是组件里——
 * 两处各自实现一份，迟早会出现「表格显示 A、弹窗显示 B」的偏差。
 */
export function repoSlug(url: string): string {
  const trimmed = url.replace(/\/+$/, "").replace(/\.git$/, "");
  // 先去掉协议：否则 `https://github.com` 会被拆成 ["https:", "", "github.com"]，
  // 取最后两段得到 `/github.com`，前面多一个斜杠。
  const parts = trimmed.replace(/^https?:\/\//i, "").split("/").filter(Boolean);
  if (parts.length === 0) return "";
  return parts.length >= 2
    ? `${parts[parts.length - 2]}/${parts[parts.length - 1]}`
    : parts[0];
}

/**
 * 把删除结果拼成一句能核对的提示。
 *
 * 只报「删除成功」等于什么都没说：用户删的是一条有 600 条提交的仓库，
 * 还是刚接入的空壳，对他的判断完全不同。0 的项直接省略，避免堆一串 0。
 */
export function removalSummary(counts: {
  commits: number;
  feature_vectors: number;
  predictions: number;
}): string {
  const parts: string[] = [];
  if (counts.commits > 0) parts.push(`${counts.commits} 条提交`);
  if (counts.predictions > 0) parts.push(`${counts.predictions} 条预测`);
  if (counts.feature_vectors > 0) parts.push(`${counts.feature_vectors} 份特征`);
  return parts.length > 0 ? `同时清除了 ${parts.join("、")}` : "该仓库没有已入库的数据";
}
