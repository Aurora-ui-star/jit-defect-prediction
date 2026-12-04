import { Button, Form, Input, Select } from "antd";

import {
  FEATURE_SET_CHOICES,
  FEATURE_SET_DESCRIPTIONS,
} from "../utils/featureSet";
import type { FeatureSetChoice } from "../utils/featureSet";
import { LabelWithTip } from "./HelpTip";
import { MAX_COMMITS_RANGE } from "../utils/repositories";
import type { RepositoryFormErrors } from "../utils/repositories";

interface RepositoryFormProps {
  submitting: boolean;
  /** 提交接入表单；由父组件负责实际请求与校验结果回填 */
  onSubmit: (input: {
    url: string;
    maxCommits: string;
    featureSet: FeatureSetChoice;
  }) => void;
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
  const [form] = Form.useForm<{
    url: string;
    maxCommits: string;
    featureSet: FeatureSetChoice;
  }>();

  return (
    <Form
      form={form}
      layout="vertical"
      colon={false}
      requiredMark={false}
      initialValues={{ url: "", maxCommits: "", featureSet: "kamei14" }}
      onFinish={(values) =>
        onSubmit({
          url: values.url ?? "",
          maxCommits: values.maxCommits ?? "",
          featureSet: (values.featureSet ?? "kamei14") as FeatureSetChoice,
        })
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

      {/* 特征集：接入时定下，之后这个仓库的训练与数据集只用这一档。
          放在接入环节而不是训练页，是为了让口径在仓库级别固定下来 —— 
          同一个仓库先后用不同特征集训练，模型之间就没法比了。 */}
      <Form.Item
        label={
          <LabelWithTip label="特征集" title="这一步选定后就不能改了">
            <p>
              决定这个仓库用哪套特征训练。选定后，训练页与数据集页<strong>只提供这一档</strong>，
              不再让你切换。
            </p>
            <ul>
              {FEATURE_SET_CHOICES.map((choice) => (
                <li key={choice.value}>
                  <strong>{choice.label}</strong>：{FEATURE_SET_DESCRIPTIONS[choice.value]}
                </li>
              ))}
            </ul>
            <p>
              想让同一个仓库用另一套特征训练？再接入一个仓库并选那一档。
              两个仓库的代码相同但特征不同，正好可以对比两套特征的效果。
            </p>
          </LabelWithTip>
        }
        name="featureSet"
        className="repo-form-featureset-item"
        extra="选定后不可更改；要换口径请重新接入一个仓库。"
      >
        <Select
          aria-label="特征集"
          style={{ width: "100%" }}
          options={FEATURE_SET_CHOICES}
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

    </Form>
  );
}
