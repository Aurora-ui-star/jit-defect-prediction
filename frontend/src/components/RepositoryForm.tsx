import { Button, Form, Input } from "antd";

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

/**
 * 仓库接入表单（Figma 画框 1 顶部）。
 *
 * 一行式布局：仓库地址（占满剩余宽度）+ 提交数上限（定宽）+ 主按钮，
 * 下方一行说明。字段级错误由 `validateStatus` / `help` 直接标在输入框上。
 */
export function RepositoryForm({
  submitting,
  onSubmit,
  serverErrors,
  errorMessage,
}: RepositoryFormProps) {
  const [form] = Form.useForm<{ url: string; maxCommits: string }>();

  return (
    <Form
      form={form}
      layout="vertical"
      colon={false}
      requiredMark={false}
      initialValues={{ url: "", maxCommits: "" }}
      onFinish={(values) =>
        onSubmit({ url: values.url ?? "", maxCommits: values.maxCommits ?? "" })
      }
      className="repo-form"
    >
      <Form.Item
        label="仓库地址"
        name="url"
        validateStatus={serverErrors?.url ? "error" : undefined}
        help={serverErrors?.url ? <span role="alert">{serverErrors.url}</span> : undefined}
        className="repo-form-url-item"
      >
        <Input
          placeholder="https://github.com/owner/repo"
          allowClear
          autoComplete="off"
          spellCheck={false}
        />
      </Form.Item>

      <Form.Item
        label="提交数上限"
        name="maxCommits"
        className="repo-form-limit-item"
        validateStatus={serverErrors?.max_commits ? "error" : undefined}
        help={
          serverErrors?.max_commits ? <span role="alert">{serverErrors.max_commits}</span> : undefined
        }
      >
        <Input
          placeholder={String(MAX_COMMITS_RANGE.defaultValue)}
          allowClear
          autoComplete="off"
          inputMode="numeric"
        />
      </Form.Item>

      <Form.Item
        className="repo-form-submit-item"
        label={<span className="sr-only">提交操作</span>}
      >
        <Button type="primary" htmlType="submit" loading={submitting} disabled={submitting}>
          {submitting ? "提交中…" : "开始分析"}
        </Button>
      </Form.Item>

      {errorMessage && (
        <div className="repo-form-error" role="alert">
          {errorMessage}
        </div>
      )}

      <p className="form-hint">
        仅支持公开仓库；提交数上限可留空，默认 {MAX_COMMITS_RANGE.defaultValue}（
        {MAX_COMMITS_RANGE.min}–{MAX_COMMITS_RANGE.max}）。
      </p>
    </Form>
  );
}
