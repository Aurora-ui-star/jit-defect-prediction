import { useState } from "react";
import type { FormEvent } from "react";

import { MAX_COMMITS_RANGE } from "../utils/repositories";
import type { RepositoryFormErrors } from "../utils/repositories";

interface RepositoryFormProps {
  submitting: boolean;
  /** 提交接入表单；由父组件负责实际请求与校验结果回填 */
  onSubmit: (input: { url: string; maxCommits: string }) => void;
  /** 后端返回的字段级错误，优先于本地校验展示 */
  serverErrors?: RepositoryFormErrors;
  /** 非字段级错误（如网络失败）的整体提示 */
  errorMessage?: string | null;
}

/** 仓库接入表单：填写公开仓库地址与可选的提交数上限。 */
export function RepositoryForm({
  submitting,
  onSubmit,
  serverErrors,
  errorMessage,
}: RepositoryFormProps) {
  const [url, setUrl] = useState("");
  const [maxCommits, setMaxCommits] = useState("");

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSubmit({ url, maxCommits });
  };

  return (
    <form className="repo-form" onSubmit={handleSubmit} noValidate>
      <div className="repo-form-row">
        <label className="filter-item repo-form-url" htmlFor="repo-url">
          <span>仓库地址</span>
          <input
            id="repo-url"
            value={url}
            placeholder="https://github.com/owner/repo"
            onChange={(event) => setUrl(event.target.value)}
          />
        </label>

        <label className="filter-item" htmlFor="repo-max-commits">
          <span>提交数上限</span>
          <input
            id="repo-max-commits"
            value={maxCommits}
            inputMode="numeric"
            size={8}
            placeholder={String(MAX_COMMITS_RANGE.defaultValue)}
            onChange={(event) => setMaxCommits(event.target.value)}
          />
        </label>

        <button type="submit" disabled={submitting}>
          {submitting ? "提交中…" : "开始分析"}
        </button>
      </div>

      {serverErrors?.url && (
        <p className="field-error" role="alert">
          {serverErrors.url}
        </p>
      )}
      {serverErrors?.max_commits && (
        <p className="field-error" role="alert">
          {serverErrors.max_commits}
        </p>
      )}
      {errorMessage && (
        <p className="field-error" role="alert">
          {errorMessage}
        </p>
      )}

      <p className="muted form-hint">
        仅支持公开仓库；提交数上限可留空，默认 {MAX_COMMITS_RANGE.defaultValue}（
        {MAX_COMMITS_RANGE.min}–{MAX_COMMITS_RANGE.max}）。
      </p>
    </form>
  );
}
