// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DatasetPage } from "./DatasetPage";
import { renderWithState } from "../test/consoleTestUtils";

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

/** 按路径分发响应；返回被请求的路径列表供断言。 */
function stubApi(overrides: Record<string, unknown> = {}): string[] {
  const paths: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    const path = String(url);
    paths.push(path);
    let payload: unknown = STATS;
    if (path.includes("/repositories?")) payload = REPOSITORIES;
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

    await userEvent.click(await screen.findByRole("button", { name: "公开数据集" }));

    expect(await screen.findByText("上传公开数据集")).toBeTruthy();
    expect(screen.getByLabelText("选择 CSV 文件")).toBeTruthy();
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

  it("清洗步骤包含冲突标注处理", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("8405");

    expect(screen.getByLabelText("去除重复样本")).toBeTruthy();
    expect(screen.getByLabelText("处理缺失特征")).toBeTruthy();
    expect(screen.getByLabelText("处理不一致标注")).toBeTruthy();
  });

  it("清洗后展示冲突标注的前后计数与实际执行的步骤", async () => {
    stubApi({
      "/clean": {
        code: 0,
        message: "ok",
        traceId: "t",
        data: {
          steps: ["dedupe"],
          before: { total: 100, labeled: 40, defects: 10, inconsistent: 3 },
          after: { total: 88, labeled: 40, defects: 10, inconsistent: 3 },
          executed_at: "2026-11-12T12:00:00+00:00",
        },
      },
    });
    render(<DatasetPage />);

    await screen.findByText("8405");
    await userEvent.click(screen.getByLabelText("去除重复样本"));
    await userEvent.click(screen.getByRole("button", { name: "执行清洗" }));

    expect(await screen.findByLabelText("本次已执行清洗步骤")).toBeTruthy();
    expect(screen.getByText(/冲突标注 3 → 3/)).toBeTruthy();
    expect(screen.getAllByText("去除重复样本").length).toBeGreaterThan(1);
  });

  it("未清洗时分布图给出说明而不是空白", async () => {
    stubApi();
    render(<DatasetPage />);

    expect(await screen.findByText(/尚未执行清洗/)).toBeTruthy();
    expect(screen.getByText(/清洗前（100 条）/)).toBeTruthy();
  });

  it("14 维特征直接摊在样本表里，不需要点开", async () => {
    stubApi();
    render(<DatasetPage />);

    await screen.findByText("e02e001090");
    // 表头直接出现全部 14 个特征短名（不再藏进展开行）
    // 用 columnheader 定位表头：同一批短名也出现在下方「分布特征」下拉的选项里，
    // 按纯文本查会命中多处。
    for (const short of ["NS", "ND", "NF", "Entropy", "LA", "LD", "LT", "FIX", "NDEV", "AGE", "SEXP", "REXP", "EXP", "NUC"]) {
      expect(
        screen.getAllByRole("columnheader").some((th) => th.textContent?.startsWith(short)),
      ).toBe(true);
    }
    // 也不再存在「展开」按钮
    expect(document.querySelectorAll(".ant-table-row-expand-icon").length).toBe(0);
  });

  it("「只看已标注」筛选已移除，不再出现在筛选栏", async () => {
    stubApi();
    render(<DatasetPage />);
    await screen.findByText("e02e001090");

    expect(screen.queryByText("只看已标注")).toBeNull();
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

  it("特征集跟随接入时的选择，页面上不给切换", async () => {
    stubApi();
    render(<DatasetPage />);
    await screen.findByText("8405");

    const featureSetSelect = screen.getByRole("combobox", { name: "特征集" });
    // 只读：仓库在接入时就定下了口径，这里再让用户切会造成样本与模型对不上
    expect((featureSetSelect as HTMLInputElement).disabled).toBe(true);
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

});

describe("数据集页 —— 特征集与语义向量", () => {
  const semanticVector = Array.from({ length: 768 }, (_, index) =>
    Number((index / 768).toFixed(4)),
  );

  function repositoriesWith(featureSets: string[]) {
    return {
      ...REPOSITORIES,
      data: {
        ...REPOSITORIES.data,
        total: 1,
        items: [
          {
            ...REPOSITORIES.data.items[0],
            feature_sets: featureSets,
          },
        ],
      },
    };
  }

  function samplesWith(
    featureSet: string,
    options: { semantic?: boolean; features?: Record<string, unknown> } = {},
  ) {
    return {
      ...SAMPLES,
      data: {
        ...SAMPLES.data,
        feature_set: featureSet,
        items: [
          {
            ...SAMPLES.data.items[0],
            feature_set: featureSet,
            features: options.features ?? FEATURES,
            ...(options.semantic ? { semantic_vector: semanticVector } : {}),
          },
        ],
      },
    };
  }

  it("仅语义仓库隐藏 14 维列，并可按需查看完整 768 维向量", async () => {
    const paths = stubApi({
      "/repositories?": repositoriesWith(["semantic"]),
      "/samples": samplesWith("semantic", { semantic: true, features: {} }),
      "/sample-stats": {
        ...STATS,
        data: { ...STATS.data, feature_set: "semantic" },
      },
      "/feature-distribution": {
        ...DIST_BEFORE,
        data: { ...DIST_BEFORE.data, feature: "s0", feature_set: "semantic" },
      },
    });
    renderWithState(<DatasetPage />, { repo: 7, featureSet: "semantic" });

    await screen.findByText("e02e001090");

    const headers = screen.getAllByRole("columnheader").map((th) => th.textContent ?? "");
    expect(headers.some((text) => text.startsWith("NS"))).toBe(false);
    expect(paths.some((p) => p.includes("/samples?") && p.includes("feature_set=semantic"))).toBe(
      true,
    );
    expect(
      paths.some((p) => p.includes("/sample-stats") && p.includes("feature_set=semantic")),
    ).toBe(true);
    expect(
      paths.some(
        (p) => p.includes("/feature-distribution") && p.includes("feature_set=semantic"),
      ),
    ).toBe(true);

    await userEvent.click(
      await screen.findByRole("button", { name: "查看语义向量（768 维）" }),
    );

    const grid = await screen.findByLabelText("代码语义向量");
    expect(grid.querySelectorAll(".semantic-vector-item").length).toBe(768);
    expect(within(grid).getByText("s0")).toBeTruthy();
    expect(within(grid).getByText("s767")).toBeTruthy();
  });

  it("组合特征集同时显示 14 维列与语义向量入口", async () => {
    stubApi({
      "/repositories?": repositoriesWith(["kamei14+semantic"]),
      "/samples": samplesWith("kamei14+semantic", { semantic: true }),
    });
    renderWithState(<DatasetPage />, { repo: 7, featureSet: "kamei14+semantic" });

    await screen.findByText("e02e001090");

    const headers = screen.getAllByRole("columnheader").map((th) => th.textContent ?? "");
    expect(headers.some((text) => text.startsWith("NS"))).toBe(true);
    expect(
      await screen.findByRole("button", { name: "查看语义向量（768 维）" }),
    ).toBeTruthy();
  });

  it("切换特征集重置分页并按新特征集重查", async () => {
    const paths = stubApi({
      "/repositories?": repositoriesWith(["kamei14", "semantic"]),
      "/samples": {
        ...SAMPLES,
        data: { ...SAMPLES.data, total: 300 },
      },
      "/feature-distribution": DIST_BEFORE,
    });
    renderWithState(<DatasetPage />, { repo: 7, featureSet: "kamei14" });

    await screen.findByText("e02e001090");
    await userEvent.click(document.querySelector(".ant-pagination-item-2") as HTMLElement);
    await waitFor(() =>
      expect(paths.some((p) => p.includes("/samples?") && p.includes("page=2"))).toBe(true),
    );

    await userEvent.click(screen.getByRole("combobox", { name: "特征集" }));
    await userEvent.click(await screen.findByTitle("代码语义"));

    await waitFor(() =>
      expect(
        paths.some(
          (p) =>
            p.includes("/samples?") &&
            p.includes("feature_set=semantic") &&
            p.includes("page=1"),
        ),
      ).toBe(true),
    );
    expect(paths.some((p) => p.includes("/feature-distribution") && p.includes("feature_set=semantic"))).toBe(
      true,
    );
  });
});
