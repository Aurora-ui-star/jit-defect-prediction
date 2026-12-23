import { Button, Form, Input, Select, Switch } from "antd";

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
    featureSets: FeatureSetChoice[];
    skipLabeling: boolean;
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
    featureSets: FeatureSetChoice[];
    skipLabeling: boolean;
  }>();

  return (
    <Form
      form={form}
      layout="vertical"
      colon={false}
      requiredMark={false}
      initialValues={{
        url: "",
        maxCommits: "",
        featureSets: ["kamei14"],
        skipLabeling: false,
      }}
      onFinish={(values) =>
        onSubmit({
          url: values.url ?? "",
          maxCommits: values.maxCommits ?? "",
          featureSets: (values.featureSets ?? []) as FeatureSetChoice[],
          skipLabeling: Boolean(values.skipLabeling),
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

      {/* 特征集：接入时勾选，之后这个仓库的训练与数据集只用勾过的这几档。
          放在接入环节而不是训练页，是为了让口径在仓库级别固定下来 —— 
          同一个仓库先后用不同特征集训练，模型之间就没法比了。
          多选的意义：同时勾「仅 14 维」和「14 维 + 语义」，就能在同一批样本上
          做消融对比，比接入两个一模一样的仓库干净得多。 */}
      <Form.Item
        label={
          <LabelWithTip label="特征集" title="可以多选，选定后不能改">
            <p>
              决定这个仓库能用哪几套特征训练。<strong>可以多选</strong>，
              选定后训练页与数据集页只在这几档之间切换，不会再出现别的口径。
            </p>
            <ul>
              {FEATURE_SET_CHOICES.map((choice) => (
                <li key={choice.value}>
                  <strong>{choice.label}</strong>：{FEATURE_SET_DESCRIPTIONS[choice.value]}
                </li>
              ))}
            </ul>
            <p>
              想对比「加了语义特征到底有没有用」，把前两档一起勾上就行：
              同一批样本、同一个训练集切分，只有特征不同，差异才说明是特征带来的。
            </p>
            <p>选定后不可更改；要换口径请重新接入一个仓库。</p>
          </LabelWithTip>
        }
        name="featureSets"
        className="repo-form-featureset-item"
        rules={[
          { required: true, message: "至少选一档特征集", type: "array", min: 1 },
        ]}
      >
        <Select
          aria-label="特征集"
          mode="multiple"
          style={{ width: "100%" }}
          placeholder="至少选一档"
          options={FEATURE_SET_CHOICES}
        />
      </Form.Item>

      <Form.Item
        name="skipLabeling"
        valuePropName="checked"
        className="repo-form-skip-labeling-item"
        label={
          <LabelWithTip label="跳过缺陷标注（SZZ）" title="什么情况下跳过标注">
            <p>
              打开后，这个仓库只做克隆、提交解析与 14 维特征计算，
              <strong>不运行 SZZ 缺陷标注</strong>，提交的缺陷标签保持为空。
            </p>
            <p>
              适合还没有历史缺陷数据、只想先对提交打分排优先级的情况：
              特征算好后可以在「预测」页用已有模型预测，不需要标签。
            </p>
            <p>该设置只影响这个仓库，之后可在仓库管理页重新接入时调整。</p>
          </LabelWithTip>
        }
      >
        <Switch aria-label="跳过缺陷标注" />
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
