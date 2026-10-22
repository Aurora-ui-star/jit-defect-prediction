// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardPage } from "./DashboardPage";

// ECharts 依赖 canvas，jsdom 无实现；这里只验证数据流与文案，图表本身用替身
vi.mock("../components/charts/TrendCharts", () => ({
  DefectRateChart: ({ points }: { points: unknown[] }) => (
    <div data-testid="defect-chart">{points.length}</div>
  ),
  CommitVolumeChart: ({ points }: { points: unknown[] }) => (
    <div data-testid="volume-chart">{points.length}</div>
  ),
}));

const REPO = {
  id: 1,
  url: "https://github.com/octocat/Spoon-Knife",
  default_branch: "main",
  max_commits: 2000,
  status: "DONE" as const,
  commits: 3,
  high_risk_commits: 1,
  created_at: "2026-10-18T10:00:00+08:00",
  last_analyzed_at: "2026-10-18T12:00:00+08:00",
};

/** 趋势响应形状；`defect_rate_delta` 允许为 null（数据不足两个月时后端返回 null）。 */
interface TrendPayload {
  repository_id: number;
  months: number;
  points: Array<{
    period: string;
    commits: number;
    defect_commits: number;
    defect_rate: number;
    high_risk_commits: number;
  }>;
  summary: {
    total_commits: number;
    defect_commits: number;
    defect_rate: number;
    high_risk_commits: number;
    high_risk_share: number;
    defect_rate_delta: number | null;
  };
}

function trendPayload(overrides: Record<string, unknown> = {}): TrendPayload {
  return {
    repository_id: 1,
    months: 12,
    points: [
      { period: "2026-08", commits: 2, defect_commits: 0, defect_rate: 0, high_risk_commits: 0 },
      {
        period: "2026-09",
        commits: 4,
        defect_commits: 1,
        defect_rate: 0.25,
        high_risk_commits: 1,
      },
    ],
    summary: {
      total_commits: 6,
      defect_commits: 1,
      defect_rate: 0.1667,
      high_risk_commits: 1,
      high_risk_share: 0.1667,
      defect_rate_delta: 0.25,
      ...overrides,
    },
  };
}

/** 模拟后端：/trend 返回趋势，其余按仓库列表返回。 */
function stubFetch(trend: TrendPayload) {
  vi.stubGlobal("fetch", (input: string) => {
    const url = String(input);
    const body = url.includes("/trend")
      ? { code: 0, message: "ok", data: trend, traceId: "t" }
      : {
          code: 0,
          message: "ok",
          data: { total: 1, page: 1, size: 20, items: [REPO] },
          traceId: "t",
        };
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(body),
    } as unknown as Response);
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

beforeEach(() => {
  vi.restoreAllMocks();
});

describe("DashboardPage —— 指标卡", () => {
  it("展示提交总数与缺陷引入比例", async () => {
    stubFetch(trendPayload());
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText("已分析提交总数")).toBeTruthy();
    expect(screen.getByText("6")).toBeTruthy();
    // Statistic 把数值与 % 后缀渲染在同一节点内，用正则避免全字匹配失败
    expect(screen.getByText(/16\.7/)).toBeTruthy();
  });

  it("环比为正时用上升箭头", async () => {
    stubFetch(trendPayload({ defect_rate_delta: 0.25 }));
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText(/↑/)).toBeTruthy();
    expect(screen.getByText(/25.0 个百分点/)).toBeTruthy();
  });

  it("环比为负时用下降箭头", async () => {
    stubFetch(trendPayload({ defect_rate_delta: -0.08 }));
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText(/↓/)).toBeTruthy();
    expect(screen.getByText(/8.0 个百分点/)).toBeTruthy();
  });

  it("不足两个月时说明暂无环比，而不是显示 0", async () => {
    stubFetch(trendPayload({ defect_rate_delta: null }));
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText(/数据不足两个月，暂无环比/)).toBeTruthy();
  });

  it("展示高风险提交数与占比", async () => {
    stubFetch(trendPayload());
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText("高风险提交")).toBeTruthy();
    expect(screen.getByText(/占全部提交 16.7%/)).toBeTruthy();
  });
});

describe("DashboardPage —— 图表", () => {
  it("有提交数据时渲染两张图", async () => {
    stubFetch(trendPayload());
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByTestId("defect-chart")).toBeTruthy();
    expect(screen.getByTestId("volume-chart")).toBeTruthy();
  });

  it("有提交但缺陷引入全为 0 时，给出说明而不是一条看不见的平线", async () => {
    // 折线全贴 0% 轴时与「图表没渲染」无法区分，必须用文案说明
    stubFetch({
      repository_id: 1,
      months: 12,
      points: [
        { period: "2026-08", commits: 12, defect_commits: 0, defect_rate: 0, high_risk_commits: 0 },
        { period: "2026-09", commits: 30, defect_commits: 0, defect_rate: 0, high_risk_commits: 0 },
      ],
      summary: {
        total_commits: 42,
        defect_commits: 0,
        defect_rate: 0,
        high_risk_commits: 0,
        high_risk_share: 0,
        defect_rate_delta: 0,
      },
    });
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText(/该观察周期内没有标注为缺陷引入的提交/)).toBeTruthy();
    expect(screen.queryByTestId("defect-chart")).toBeNull();
    // 提交量柱状图仍有数据，不能被一起隐藏
    expect(screen.getByTestId("volume-chart")).toBeTruthy();
  });

  it("全部月份提交为 0 时给出说明而不是空白图", async () => {
    stubFetch({
      repository_id: 1,
      months: 12,
      points: [
        { period: "2026-09", commits: 0, defect_commits: 0, defect_rate: 0, high_risk_commits: 0 },
      ],
      summary: {
        total_commits: 0,
        defect_commits: 0,
        defect_rate: 0,
        high_risk_commits: 0,
        high_risk_share: 0,
        defect_rate_delta: null,
      },
    });
    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);

    expect(await screen.findByText(/暂无提交数据，无法绘制趋势/)).toBeTruthy();
    expect(screen.queryByTestId("defect-chart")).toBeNull();
  });
});

describe("DashboardPage —— 仓库选择", () => {
  it("未指定仓库时自动选第一个已完成的仓库", async () => {
    stubFetch(trendPayload());
    const onSelect = vi.fn();
    render(<DashboardPage repositoryId={null} onSelectRepository={onSelect} />);

    await waitFor(() => expect(onSelect).toHaveBeenCalledWith(1));
  });

  it("切换仓库后重新拉取趋势", async () => {
    stubFetch(trendPayload());
    const urls: string[] = [];
    const original = globalThis.fetch;
    vi.stubGlobal("fetch", (input: string) => {
      urls.push(String(input));
      return original(input as RequestInfo);
    });

    render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);
    await screen.findByText("已分析提交总数");

      const user = userEvent.setup();
      // 组合框顺序：0 = 仓库，1 = 时间粒度，2 = 观察窗口
      await user.click(screen.getAllByRole("combobox")[2]);
      const options = await screen.findAllByText(/近 6 个月/);
      await user.click(options[options.length - 1]);

      await waitFor(() => expect(urls.some((url) => url.includes("months=6"))).toBe(true));
    });

    it("可按周查看趋势", async () => {
      stubFetch(trendPayload());
      const urls: string[] = [];
      const original = globalThis.fetch;
      vi.stubGlobal("fetch", (input: string) => {
        urls.push(String(input));
        return original(input as RequestInfo);
      });

      render(<DashboardPage repositoryId={1} onSelectRepository={() => {}} />);
      await screen.findByText("已分析提交总数");

      const user = userEvent.setup();
      // 组合框顺序：0 = 仓库，1 = 时间粒度
      await user.click(screen.getAllByRole("combobox")[1]);
      const weekOption = await screen.findByText("按周");
      await user.click(weekOption);

      await waitFor(() =>
        expect(urls.some((url) => url.includes("granularity=week"))).toBe(true),
      );
    });

  it("仓库不存在时给出明确错误", async () => {
    vi.stubGlobal("fetch", () =>
      Promise.resolve({
        ok: false,
        status: 404,
        json: () =>
          Promise.resolve({
            code: "REPOSITORY_NOT_FOUND",
            message: "仓库 9 不存在",
            data: null,
            traceId: "t",
          }),
      } as unknown as Response),
    );
    render(<DashboardPage repositoryId={9} onSelectRepository={() => {}} />);

    expect(await screen.findByText(/仓库不存在（REPOSITORY_NOT_FOUND）/)).toBeTruthy();
  });
});
