// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithState } from "../test/consoleTestUtils";

import { TrainingPage } from "./TrainingPage";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const REPOSITORIES = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 1,
    page: 1,
    size: 50,
    items: [
      {
        id: 7,
        url: "https://github.com/eclipse-jgit/jgit.git",
        default_branch: "master",
        max_commits: 600,
        status: "DONE",
        commits: 600,
        high_risk_commits: 223,
        created_at: "2026-10-29T08:19:16+00:00",
        last_analyzed_at: "2026-10-29T08:19:54+00:00",
        stage: null,
        progress_done: 600,
        progress_total: 600,
        progress_percent: 100,
        progress_updated_at: null,
      },
    ],
  },
};

const ALGORITHMS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    algorithms: [
      {
        key: "logistic",
        name: "逻辑回归",
        category: "classic",
        description: "可解释性强，适合作为基线",
        params: [],
      },
      {
        key: "random_forest",
        name: "随机森林",
        category: "classic",
        description: "对非线性关系稳健",
        params: [
          {
            key: "n_estimators",
            label: "树的数量",
            type: "int",
            default: 200,
            min: 10,
            max: 1000,
            step: 10,
            choices: null,
          },
        ],
      },
      {
        key: "dnn",
        name: "深度神经网络",
        category: "deep",
        description: "拟合高阶交互",
        params: [
          {
            key: "epochs",
            label: "训练轮数",
            type: "int",
            default: 3,
            min: 1,
            max: 200,
            step: 1,
            choices: null,
          },
          {
            key: "learning_rate",
            label: "学习率",
            type: "float",
            default: 0.001,
            min: 0.0001,
            max: 0.1,
            step: 0.0001,
            choices: null,
          },
        ],
      },
    ],
  },
};

/** 训练完成后的批次：一个深度模型有曲线，一个经典模型无曲线。 */
const BATCH_DONE = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    batch_id: "batch-1",
    repository_id: 7,
    status: "DONE",
    message: null,
    config: {
      feature_set: "kamei14",
      models: ["random_forest", "dnn"],
      train_ratio: 0.8,
      hyperparams: {},
    },
    split: { train_samples: 40, test_samples: 11 },
    models: [
      {
        model_run_id: 11,
        key: "random_forest",
        name: "随机森林",
        status: "DONE",
        error: null,
        metrics: {
          auc: 0.812,
          f1: 0.55,
          precision: 0.5,
          mcc: 0.31,
          recall_at_20pct_loc: 0.42,
          popt: 0.63,
        },
        history: [],
        is_active: true,
      },
      {
        model_run_id: 12,
        key: "dnn",
        name: "深度神经网络",
        status: "DONE",
        error: null,
        metrics: {
          auc: null,
          f1: null,
          precision: null,
          mcc: null,
          recall_at_20pct_loc: null,
          popt: null,
        },
        history: [
          { epoch: 1, loss: 0.62, val_auc: 0.61 },
          { epoch: 2, loss: 0.41, val_auc: 0.74 },
          { epoch: 3, loss: 0.33, val_auc: 0.79 },
        ],
        is_active: false,
      },
    ],
  },
};

const COMPARISON_START = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    comparison_id: "cmp-1",
    split: { train_samples: 40, test_samples: 11 },
    common_samples: 51,
    batches: [
      { feature_set: "kamei14", batch_id: "cmp-1-expert" },
      { feature_set: "kamei14+semantic", batch_id: "cmp-1-semantic" },
    ],
  },
};

const COMPARISON_DONE = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    comparison_id: "cmp-1",
    batches: [
      {
        ...BATCH_DONE.data,
        batch_id: "cmp-1-expert",
        config: { ...BATCH_DONE.data.config, feature_set: "kamei14" },
      },
      {
        ...BATCH_DONE.data,
        batch_id: "cmp-1-semantic",
        config: { ...BATCH_DONE.data.config, feature_set: "kamei14+semantic" },
      },
    ],
  },
};

interface StubOptions {
  repositories?: unknown;
  algorithms?: unknown;
  train?: unknown;
  comparisonStart?: unknown;
  comparison?: unknown;
  batch?: unknown;
  batchFails?: boolean;
  activate?: unknown;
  datasets?: unknown;
  datasetTrain?: unknown;
}

const DATASETS_EMPTY = { code: 0, message: "ok", traceId: "t", data: { total: 0, items: [] } };

const DATASET_TRAIN_START = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    batch_id: "batch-dataset-1",
    dataset_id: 9,
    dataset_name: "team-labels",
    status: "RUNNING",
    models: ["logistic", "random_forest", "xgboost", "naive_bayes"],
    split: { train_samples: 9, test_samples: 3 },
  },
};

const DATASETS_ONE = {
  code: 0,
  traceId: "t",
  data: {
    total: 1,
    items: [
      {
        id: 9,
        dataset_key: "9",
        name: "team-labels",
        source_url: null,
        label_scheme: "commit",
        sample_count: 12,
        quality_note: null,
        imported_at: "2026-11-01T10:00:00",
      },
    ],
  },
};

/** 按路径分发响应；返回被请求的路径与请求体记录。 */
function stubApi(options: StubOptions = {}) {
  const calls: { path: string; body?: unknown }[] = [];
  vi.stubGlobal("fetch", (url: string, init: RequestInit = {}) => {
    const path = String(url);
    calls.push({ path, body: init.body ? JSON.parse(String(init.body)) : undefined });

    let payload: unknown = { code: 0, message: "ok", traceId: "t", data: null };
    if (path.includes("/repositories?")) payload = options.repositories ?? REPOSITORIES;
    else if (path.includes("/algorithms")) payload = options.algorithms ?? ALGORITHMS;
    else if (path.includes("/datasets")) payload = options.datasets ?? DATASETS_EMPTY;
    else if (path.includes("/training-comparisons/")) {
      payload = options.comparison ?? COMPARISON_DONE;
    } else if (path.includes("/train-comparison")) {
      payload = options.comparisonStart ?? COMPARISON_START;
    }
    else if (path.includes("/models/dataset")) {
      payload = options.datasetTrain ?? DATASET_TRAIN_START;
    } else if (path.includes("/training-batches/")) {
      // 必须放在 /train 之前：`training-batches` 里含 `train`，顺序反了会被误判
      payload = options.batch ?? BATCH_DONE;
    } else if (path.includes("/train")) {
      payload =
        options.train ?? {
          code: 0,
          message: "ok",
          traceId: "t",
          data: { batch_id: "batch-1", status: "QUEUED" },
        };
    } else if (path.includes("/activate")) {
      payload = options.activate ?? { code: 0, message: "ok", traceId: "t", data: {} };
    }

    const failed = options.batchFails && path.includes("/training-batches/");
    const response = {
      ok: !failed,
      status: failed ? 500 : 200,
      json: () =>
        Promise.resolve(
          failed
            ? { code: "INTERNAL_ERROR", message: "服务异常", data: null, traceId: "t" }
            : payload,
        ),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return calls;
}

describe("训练页", () => {
  it("算法与参数表单由接口驱动，无参数算法的 params 为空不报错", async () => {
    stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    expect(await screen.findByText("随机森林")).toBeTruthy();
    expect(screen.getByText("深度神经网络")).toBeTruthy();
    expect(screen.getByText("经典机器学习")).toBeTruthy();
    expect(screen.getByText("深度学习")).toBeTruthy();

    // 默认全选，因此两个参数控件都应出现
    expect(await screen.findByLabelText("树的数量")).toBeTruthy();
    expect(screen.getByLabelText("训练轮数")).toBeTruthy();
    expect(screen.getByLabelText("学习率")).toBeTruthy();

    // 无参数的算法显示明确提示，而不是空白
    expect(screen.getByText("该算法无可用超参数")).toBeTruthy();
  });

  it("没有可选仓库时无法开始训练", async () => {
    stubApi({
      repositories: { code: 0, message: "ok", traceId: "t", data: { total: 0, page: 1, size: 50, items: [] } },
    });
    // 显式清空状态：否则上一个用例留在 URL 里的 repo 会让按钮变成可点
    renderWithState(<TrainingPage />);

    const button = await screen.findByRole("button", { name: "开始训练" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("请先选择仓库")).toBeTruthy();
  });

  it("训练集比例超出 0.5~0.9 时拦下并提示", async () => {
    stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    const ratio = await screen.findByLabelText("训练集比例");
    fireEvent.change(ratio, { target: { value: "0.3" } });

    expect(await screen.findByText(/允许 0.5 ~ 0.9/)).toBeTruthy();
    await waitFor(() =>
      expect(
        (screen.getByRole("button", { name: "开始训练" }) as HTMLButtonElement).disabled,
      ).toBe(true),
    );
  });

  it("超参越界时标错并禁止提交", async () => {
    stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    const trees = await screen.findByLabelText("树的数量");
    fireEvent.change(trees, { target: { value: "5" } });

    expect(await screen.findByText("有参数取值不合法，请先修正")).toBeTruthy();
    expect((screen.getByRole("button", { name: "开始训练" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("取消勾选算法后不再提交该模型", async () => {
    const calls = stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByLabelText("逻辑回归"));
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    await waitFor(() => expect(calls.some((c) => c.path.includes("/train"))).toBe(true));
    const trainCall = calls.find((c) => c.path.includes("/train"));
    const body = trainCall?.body as { models: string[]; train_ratio: number };
    expect(body.models).not.toContain("logistic");
    expect(body.models).toContain("dnn");
  });

  it("训练完成后展示切分结果、指标与生效标记", async () => {
    stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    expect(await screen.findByText(/训练 40 条 \/ 测试 11 条/, {}, { timeout: 8000 })).toBeTruthy();
    expect(screen.getByText("0.812")).toBeTruthy();
    // 指标为 null 时显示「—」，不能显示 0
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
    expect(screen.getByText("当前默认")).toBeTruthy();
    expect(screen.getByRole("button", { name: "查看风险提交" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "比较全部模型" })).toBeTruthy();
  });

  it("可发起两类特征集对比并展示两侧结果", async () => {
    const calls = stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(
      screen.getByRole("button", { name: "对比两类特征集" }),
    );

    await waitFor(() =>
      expect(calls.some((call) => call.path.includes("/train-comparison"))).toBe(
        true,
      ),
    );
    expect(await screen.findByText("同切分 · 同模型")).toBeTruthy();
    await waitFor(() =>
      expect(screen.getAllByText("仅专家特征").length).toBeGreaterThan(0),
    );
    expect(screen.getAllByText("专家 + 语义").length).toBeGreaterThan(0);
    expect(screen.getByText("语义提升模型")).toBeTruthy();
    expect(
      screen.getByRole("columnheader", { name: "仅专家特征" }),
    ).toBeTruthy();
  });

  it("切走再回来后按仓库恢复最近一次对比结果", async () => {
    window.localStorage.setItem("jit-token", "test-token");
    window.localStorage.setItem(
      "jit-setting:training.last_comparisons",
      JSON.stringify({ "7": "cmp-1" }),
    );
    const calls = stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    expect(await screen.findByText("同切分 · 同模型", {}, { timeout: 8000 })).toBeTruthy();
    expect(
      calls.some((call) => call.path.includes("/training-comparisons/cmp-1")),
    ).toBe(true);
  });

  it("逐轮曲线与「无轮次」提示分别对应两类算法", async () => {
    stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));
    await screen.findByText("当前默认", {}, { timeout: 8000 });

    const expanders = document.querySelectorAll(".ant-table-row-expand-icon");
    expect(expanders.length).toBe(2);

    // 第一行是随机森林：经典模型，无轮次
    await userEvent.click(expanders[0] as HTMLElement);
    expect(await screen.findByText(/该算法无逐轮曲线/)).toBeTruthy();
    await userEvent.click(expanders[0] as HTMLElement);

    // 第二行是 DNN：有 3 轮记录，应画出曲线
    await userEvent.click(expanders[1] as HTMLElement);
    expect(await screen.findByLabelText(/共 3 轮/)).toBeTruthy();
  });

  it("轮询连续失败后降速重试并给出提示", async () => {
    stubApi({ batchFails: true });
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    // 读取失败不再让页面假死：只提示连接不稳定，并降速继续重试
    await waitFor(() => expect(screen.getByText(/连接不稳定，正在自动重试/)).toBeTruthy(), {
      timeout: 15000,
    });
  });

  it("点击设为默认会下发对应的 model_run_id", async () => {
    const calls = stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    const button = await screen.findByRole("button", { name: "设为默认" }, { timeout: 8000 });
    await userEvent.click(button);

    await waitFor(() =>
      expect(calls.some((c) => c.path.includes("/models/12/activate"))).toBe(true),
    );
  });

  it("样本不足时把后端提示原样展示（含条数）", async () => {
    stubApi({
      train: {
        code: "INSUFFICIENT_LABELED_SAMPLES",
        message: "已标注样本 13 条，低于训练所需的最小规模 40 条",
        data: null,
        traceId: "t",
      },
    });
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText(/已标注样本 13 条/)).toBeTruthy();
  });

  it("演示模式在本地生成训练结果，不调用训练接口", async () => {
    const calls = stubApi();
    renderWithState(<TrainingPage />, { view: "training", repo: 7, demo: true });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    expect(
      await screen.findByText(/演示模式：本次训练结果由前端样例数据生成/),
    ).toBeTruthy();
    expect(calls.some((call) => call.path.includes("/train"))).toBe(false);
    expect(screen.getAllByText("逻辑回归").length).toBeGreaterThan(0);
  });
});

describe("训练页 —— 公开数据集训练", () => {
  /** 切到「公开数据集训练」：训练配置卡片顶部的来源切换。 */
  async function switchToDataset() {
    await userEvent.click(screen.getByText("公开数据集训练"));
    await screen.findByTestId("dataset-select");
  }

  /** antd Select 的展开挂在 `.ant-select-selector` 上，点外层 div 不会打开下拉。 */
  async function openDatasetSelect() {
    const select = screen.getByTestId("dataset-select");
    const selector = select.querySelector(".ant-select-selector");
    expect(selector).toBeTruthy();
    await userEvent.click(selector as HTMLElement);
  }

  it("切到数据集模式后，未选数据集时禁用，选定后向 /models/dataset 提交 dataset_id", async () => {
    const calls = stubApi({ datasets: DATASETS_ONE });
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await switchToDataset();

    const trainButton = () =>
      screen.getByRole("button", { name: "开始训练" }) as HTMLButtonElement;
    expect(trainButton().disabled).toBe(true);

    await openDatasetSelect();
    await userEvent.click(await screen.findByText(/team-labels/));
    expect(trainButton().disabled).toBe(false);
    await userEvent.click(trainButton());

    await waitFor(() => expect(calls.some((c) => c.path.includes("/models/dataset"))).toBe(true));
    const body = calls.find((c) => c.path.includes("/models/dataset"))
      ?.body as Record<string, unknown>;
    expect(body.dataset_id).toBe(9);
    // 数据集训练不碰仓库训练接口
    expect(calls.some((c) => c.path.includes("/repositories/7/train"))).toBe(false);
  });

  it("没有数据集时提示先去导入，而不是给一个空下拉", async () => {
    stubApi({ datasets: DATASETS_EMPTY });
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await switchToDataset();

    expect(await screen.findByText(/还没有导入任何公开数据集/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "前往数据集页" })).toBeTruthy();
  });

  it("仓库训练不再带上 dataset_id", async () => {
    const calls = stubApi({ datasets: DATASETS_ONE });
    renderWithState(<TrainingPage />, { view: "training", repo: 7 });

    await screen.findByLabelText("树的数量");
    await userEvent.click(screen.getByRole("button", { name: "开始训练" }));

    await waitFor(() => expect(calls.some((c) => c.path.includes("/train"))).toBe(true));
    const body = calls.find((c) => c.path.includes("/train"))?.body as Record<string, unknown>;
    expect(body).not.toHaveProperty("dataset_id");
  });
});
