// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DatasetPage } from "./DatasetPage";
import { currentConsoleState, resetConsole } from "../test/consoleTestUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const REPOSITORIES = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 2,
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
      {
        id: 8,
        url: "https://github.com/psf/requests.git",
        default_branch: "main",
        max_commits: 300,
        status: "DONE",
        commits: 300,
        high_risk_commits: 10,
        created_at: "2026-10-29T08:20:00+00:00",
        last_analyzed_at: null,
        stage: null,
        progress_done: 0,
        progress_total: null,
        progress_percent: null,
        progress_updated_at: null,
      },
    ],
  },
};

const FEATURES = {
  f1_ns: 2, f2_nd: 3, f3_nf: 4, f4_entropy: 0.46,
  f5_la: 12, f6_ld: 3, f7_lt: 820, f8_fix: false,
  f9_ndev: 1, f10_age: 260, f11_sexp: 0.31,
  f12_rexp: 0.08, f13_exp: 0.72, f14_nuc: null,
};

const SAMPLES = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 2,
    page: 1,
    size: 20,
    items: [
      {
        commit_hash: "e02e0010908774eba608694814f816d7e6eb75de",
        author: "Matthias Sohn",
        committed_at: "2025-07-28T21:09:34+00:00",
        label: true,
        features: FEATURES,
      },
      {
        commit_hash: "c7975b456f1c3775bbca2f8d19e02f23de9c86e0",
        author: "Someone",
        committed_at: "2025-09-03T21:27:50+00:00",
        label: null,
        features: FEATURES,
      },
    ],
  },
};

const STATS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 8405,
    labeled: 1200,
    defects: 306,
    positive_rate: 0.255,
    duplicates: 12,
    missing: 3,
    inconsistent: 1,
    last_cleaning_at: null,
  },
};

const DIST_BEFORE = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    feature: "f7_lt",
    stage: "before",
    available: true,
    reason: null,
    total: 100,
    bins: [
      { from: 0, to: 100, count: 60 },
      { from: 100, to: 500, count: 40 },
    ],
  },
};

const DIST_AFTER_UNAVAILABLE = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    feature: "f7_lt",
    stage: "after",
    available: false,
    reason: "尚未执行清洗",
    total: 0,
    bins: [],
  },
};

const LABEL_STATS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    granularity: "year",
    buckets: [
      { period: "2024", total: 100, labeled: 40, defects: 10, positive_rate: 0.25 },
      { period: "2025", total: 80, labeled: 0, defects: 0, positive_rate: null },
    ],
  },
};

const SZZ_WITH_CHAIN = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    commit_hash: "e02e0010908774eba608694814f816d7e6eb75de",
    labeled: true,
    is_defect_introducing: true,
    defect_type: "功能缺陷",
    fix_commits: [
      {
        commit_hash: "abc1234567890",
        committed_at: "2025-08-01T10:00:00+00:00",
        author: "Fixer",
        changed_lines: 12,
      },
    ],
  },
};

const DATASETS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 1,
    items: [
      {
        id: 3,
        dataset_key: "kamei2013_jit",
        name: "Kamei JIT (2013)",
        source_url: "https://doi.org/10.1109/TSE.2012.70",
        label_scheme: "is_buggy",
        sample_count: 2,
        rows_total: 3,
        rows_invalid: 0,
        rows_duplicate: 1,
        positives: 1,
        quality_note: "导入 2 条样本",
        imported_at: "2026-11-01T10:00:00",
      },
    ],
  },
};

const DATASET_SAMPLES = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 2,
    page: 1,
    size: 10,
    stats: {
      total: 2,
      labeled: 2,
      positives: 1,
      negatives: 1,
      unlabeled: 0,
      defect_types: { 空指针: 1 },
      projects: { jdt: { total: 2, positives: 1 } },
    },
    items: [
      {
        commit_hash: "a".repeat(40),
        is_defect_introducing: true,
        defect_type: "空指针",
        source_project: "jdt",
        committed_at: "2003-10-10T16:10:00",
        features: { f1_ns: 1, f8_fix: 1 },
      },
      {
        commit_hash: "b".repeat(40),
        is_defect_introducing: false,
        defect_type: null,
        source_project: "jdt",
        committed_at: null,
        features: null,
      },
    ],
  },
};

const DATASET_MATCH = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: { total: 2, matched: 1, unmatched: 1, matched_positives: 1 },
};

const DATASET_TRAIN_START = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: { batch_id: "bench-1", status: "PENDING" },
};

const DATASET_BATCH = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    batch_id: "bench-1",
    repository_id: null,
    status: "DONE",
    message: null,
    config: {
      feature_set: "kamei14",
      models: ["logistic"],
      train_ratio: 0.8,
      hyperparams: {},
      data_source: "public_dataset",
      dataset_name: "Kamei JIT (2013)",
    },
    split: { train_samples: 2, test_samples: 1 },
    models: [
      {
        model_run_id: 1,
        key: "logistic",
        name: "logistic-dataset-3-abc",
        status: "DONE",
        error: null,
        metrics: {
          auc: 0.8,
          f1: 0.6,
          precision: 0.5,
          mcc: 0.4,
          recall_at_20pct_loc: 0.7,
          popt: 0.75,
        },
        history: [],
        is_active: false,
      },
    ],
  },
};

/** 按路径分发响应；返回被请求的路径列表供断言。 */
function stubApi(overrides: Record<string, unknown> = {}): string[] {
  const paths: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    paths.push(path);
    let payload: unknown = STATS;
    if (path.includes("/repositories?")) payload = REPOSITORIES;
    else if (path.includes("/datasets/3/samples")) payload = DATASET_SAMPLES;
    else if (path.includes("/datasets/3/match")) payload = DATASET_MATCH;
    else if (path.includes("/datasets/3/train")) payload = DATASET_TRAIN_START;
    else if (path.includes("/training-batches/bench-1")) payload = DATASET_BATCH;
    else if (path.includes("/datasets")) payload = DATASETS;
    else if (path.includes("/samples")) payload = SAMPLES;
    else if (path.includes("/sample-stats")) payload = STATS;
    else if (path.includes("/feature-distribution")) {
      payload = path.includes("stage=after") ? DIST_AFTER_UNAVAILABLE : DIST_BEFORE;
    } else if (path.includes("/label-stats")) payload = LABEL_STATS;
    else if (path.includes("/szz")) payload = SZZ_WITH_CHAIN;

    const key = Object.keys(overrides).find((k) => path.includes(k));
    if (key) payload = overrides[key];

    const response = {
      ok: true,
      status: 200,
      json: () => Promise.resolve(payload),
    };
    return Promise.resolve(response as unknown as Response);
  });
  return paths;
}

/** 展开「样本浏览」里的第一条样本；页面里现在还有一个数据集资产的预览表。 */
async function expandFirstRepositorySample() {
  const section = screen.getByText("样本浏览").closest(".ui-section-card");
  const icon = section?.querySelector(".ant-table-row-expand-icon") as HTMLElement | null;
  if (!icon) throw new Error("未找到样本浏览的展开按钮");
  await userEvent.click(icon);
}

/** 切到「公开数据集」模式；该模式下才渲染导入卡片与数据集资产。 */
async function switchToPublicMode() {
  await userEvent.click(screen.getByRole("button", { name: /使用公开数据集/ }));
}

describe("数据集页", () => {
  it("跨页面进入后展示统计与样本，且未标注样本显示「未标注」", async () => {
    stubApi();
    render(<DatasetPage />);

    expect(await screen.findByText("8405")).toBeTruthy();
    expect(screen.getByText("25.5%")).toBeTruthy();

    expect(await screen.findByText("e02e001090")).toBeTruthy();
    expect(screen.getByText("缺陷")).toBeTruthy();
    // label=null 必须显示「未标注」，不能被当成「非缺陷」
    expect(screen.getByText("未标注")).toBeTruthy();
  });

  it("导入入口位于数据集页，公开导入与 CSV 上传同时可见", async () => {
    stubApi();
    render(<DatasetPage />);

    await switchToPublicMode();
    expect(await screen.findByText("样本文件上传")).toBeTruthy();
    expect(screen.getByLabelText("选择 CSV 文件")).toBeTruthy();
  });

  it("可在自己收集与公开数据集之间切换，互不干扰", async () => {
    stubApi();
    render(<DatasetPage />);

    expect(await screen.findByText("数据清洗")).toBeTruthy();
    await switchToPublicMode();
    expect(await screen.findByText("样本文件上传")).toBeTruthy();
    expect(screen.queryByText("数据清洗")).toBeNull();
  });

  it("点击查看样本打开抽屉展示项目分布与样本", async () => {
    stubApi();
    render(<DatasetPage />);

    await switchToPublicMode();
    await screen.findAllByText("Kamei JIT (2013)");
    await userEvent.click(screen.getByRole("button", { name: "查看样本" }));

    expect(await screen.findByText("样本预览 · Kamei JIT (2013)")).toBeTruthy();
    expect(await screen.findByText(/jdt · 2 条 · 正例 50.0%/)).toBeTruthy();
    expect(await screen.findByText("a".repeat(40))).toBeTruthy();
  });

  it("数据集预览提供去模型训练页的入口", async () => {
    stubApi();
    render(<DatasetPage />);

    await switchToPublicMode();
    await screen.findAllByText("Kamei JIT (2013)");
    await userEvent.click(screen.getByRole("button", { name: "查看样本" }));

    expect(await screen.findByText("训练基准模型")).toBeTruthy();
    expect(screen.getByRole("button", { name: "去模型训练" })).toBeTruthy();
  });

  it("已标注数为 0 时正例率显示「—」而不是 0%", async () => {
    stubApi({
      "/sample-stats": {
        ...STATS,
        data: { ...STATS.data, labeled: 0, defects: 0, positive_rate: null },
      },
    });
    render(<DatasetPage />);

    await screen.findByText("8405");
    const tiles = document.querySelectorAll(".stat-tile");
    const rate = Array.from(tiles).find((tile) => tile.textContent?.includes("正例率"));
    expect(rate?.textContent).toContain("—");
    expect(rate?.textContent).not.toContain("0%");
  });

  it("仓库没有样本时给出明确提示", async () => {
    stubApi({ "/samples": { ...SAMPLES, data: { ...SAMPLES.data, total: 0, items: [] } } });
    render(<DatasetPage />);

    expect(await screen.findByText(/该仓库尚无样本/)).toBeTruthy();
  });

  it("只勾一项清洗时，提交的步骤只有那一项", async () => {
    const paths = stubApi({
      "/clean": {
        code: 0,
        message: "ok",
        traceId: "t",
        data: {
          steps: ["dedupe"],
          before: { total: 100, labeled: 40, defects: 10 },
          after: { total: 88, labeled: 40, defects: 10 },
          executed_at: "2026-11-03T12:00:00+00:00",
        },
      },
    });
    render(<DatasetPage />);

    await screen.findByText("8405");
    await userEvent.click(screen.getByLabelText("去除重复样本"));
    await userEvent.click(screen.getByRole("button", { name: "执行清洗" }));

    await waitFor(() => expect(paths.some((p) => p.includes("/clean"))).toBe(true));
    expect(await screen.findByText(/清洗前 100 条/)).toBeTruthy();
  });

  it("未勾选任何步骤时执行按钮不可点", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("8405");
    const button = screen.getByRole("button", { name: "执行清洗" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
  });

  it("清洗步骤包含归一化，且说明冲突标注会被排除", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("8405");

    expect(screen.getByLabelText("去除重复样本")).toBeTruthy();
    expect(screen.getByLabelText("归一化处理")).toBeTruthy();
    expect(screen.getByText(/同一提交被 SZZ 与上传数据集给出相反标注时，排除该样本/)).toBeTruthy();
  });

  it("清洗后展示归一化前后的均值与标准差", async () => {
    stubApi({
      "/clean": {
        code: 0,
        message: "ok",
        traceId: "t",
        data: {
          steps: ["dedupe", "normalize"],
          before: { total: 100, labeled: 40, defects: 10, inconsistent: 3 },
          after: { total: 88, labeled: 40, defects: 10, inconsistent: 3 },
          executed_at: "2026-11-12T12:00:00+00:00",
          normalization: {
            method: "min-max",
            scope: "all_included",
            samples: 88,
            features: {
              f5_la: {
                min: 0,
                max: 20,
                mean_before: 10,
                std_before: 5,
                mean_after: 0.5,
                std_after: 0.25,
              },
            },
          },
        },
      },
    });
    render(<DatasetPage />);

    await screen.findByText("8405");
    await userEvent.click(screen.getByLabelText("归一化处理"));
    await userEvent.click(screen.getByRole("button", { name: "执行清洗" }));

    expect(await screen.findByLabelText("归一化前后统计")).toBeTruthy();
    expect(screen.getByText("10.000 → 0.500")).toBeTruthy();
    expect(screen.getByText("5.000 → 0.250")).toBeTruthy();
    expect(screen.getByText(/冲突标注 3 → 3/)).toBeTruthy();
  });

  it("未清洗时分布图给出说明而不是空白", async () => {
    stubApi();
    render(<DatasetPage />);

    expect(await screen.findByText(/尚未执行清洗/)).toBeTruthy();
    expect(screen.getByText(/清洗前（100 条）/)).toBeTruthy();
  });

  it("展开样本可看 14 维特征", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("e02e001090");
    await expandFirstRepositorySample();

    expect(await screen.findByText("修改子系统数")).toBeTruthy();
    expect(screen.getByText("变更熵")).toBeTruthy();
  });

  it("查看标注溯源时展示修复提交链路", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("e02e001090");
    await expandFirstRepositorySample();
    await userEvent.click(await screen.findByRole("button", { name: "查看标注溯源" }));

    expect(await screen.findByText("功能缺陷")).toBeTruthy();
    expect(screen.getByText("abc1234567")).toBeTruthy();
  });

  it("无溯源链路时明确说明，而不是显示空列表", async () => {
    stubApi({
      "/szz": {
        code: 0,
        message: "ok",
        traceId: "t",
        data: {
          commit_hash: "c7975b456f1c3775bbca2f8d19e02f23de9c86e0",
          labeled: false,
          is_defect_introducing: null,
          defect_type: null,
          fix_commits: [],
        },
      },
    });
    render(<DatasetPage />);

    await screen.findByText("e02e001090");
    await expandFirstRepositorySample();
    await userEvent.click(await screen.findByRole("button", { name: "查看标注溯源" }));

    expect(await screen.findByText(/无溯源链路/)).toBeTruthy();
  });

  it("按年正例率里无标注年份不画成 0", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("8405");
    // 2025 年 labeled=0，应以空心断点呈现并带「无已标注样本」的可访问标签
    const empty = await screen.findByLabelText("2025 无已标注样本");
    expect(empty.getAttribute("class")).toContain("is-empty");
    expect(screen.getByLabelText(/2024 正例率 25.0%/)).toBeTruthy();
  });

  it("切换特征集后重新拉取样本", async () => {
    const paths = stubApi();
    render(<DatasetPage />);
    await screen.findByText("8405");

    const featureSetSelect = screen.getByRole("combobox", { name: "特征集" });
    await userEvent.click(featureSetSelect);
    await userEvent.click(await screen.findByTitle("14 维 + 代码语义"));

    await waitFor(() =>
      expect(
        paths.some((p) => p.includes("/samples") && p.includes("kamei14%2Bsemantic")),
      ).toBe(true),
    );
  });

  it("翻到下一页会把 page 参数传给样本接口", async () => {
    const paths = stubApi({
      "/samples": {
        ...SAMPLES,
        data: { ...SAMPLES.data, total: 300 },
      },
    });
    render(<DatasetPage />);
    await screen.findByText("8405");

    const pageTwo = document.querySelector(".ant-pagination-item-2");
    expect(pageTwo).toBeTruthy();
    await userEvent.click(pageTwo as HTMLElement);

    await waitFor(() =>
      expect(paths.some((p) => p.includes("/samples?") && p.includes("page=2"))).toBe(true),
    );
  });

  it("切换每页条数后按新条数重新请求，并回到第 1 页", async () => {
    const paths = stubApi({
      "/samples": {
        ...SAMPLES,
        data: { ...SAMPLES.data, total: 300 },
      },
    });
    render(<DatasetPage />);
    await screen.findByText("8405");

    // 先翻到第 2 页，再改每页条数：应当重新请求 size=50 且 page=1
    await userEvent.click(document.querySelector(".ant-pagination-item-2") as HTMLElement);
    await waitFor(() =>
      expect(paths.some((p) => p.includes("/samples?") && p.includes("page=2"))).toBe(true),
    );

    await userEvent.click(
      document.querySelector(".table-pagination .ant-select-selector") as HTMLElement,
    );
    await userEvent.click(await screen.findByTitle("50 条 / 页"));

    await waitFor(() =>
      expect(
        paths.some(
          (p) => p.includes("/samples?") && p.includes("size=50") && p.includes("page=1"),
        ),
      ).toBe(true),
    );
  });

  it("样本就绪后可直接进入训练，并保留仓库与特征集", async () => {
    stubApi();
    resetConsole({ repo: 7, featureSet: "kamei14+semantic" });
    render(<DatasetPage />);

    const next = await screen.findByRole("button", { name: "进入模型训练" });
    await waitFor(() => expect((next as HTMLButtonElement).disabled).toBe(false));
    await userEvent.click(next);

    expect(currentConsoleState()).toMatchObject({
      view: "training",
      repo: 7,
      featureSet: "kamei14+semantic",
    });
  });
});
