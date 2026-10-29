// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { buildFilterQuery, buildListQuery } from "../api/predictions";
import { DefectRateChart } from "../components/charts/TrendCharts";
import { ModuleDistributionChart } from "../components/charts/ModuleDistributionChart";
import type { ModuleRiskItem, TrendPoint } from "../api/types";

/**
 * 这两组测试锁住下钻链路里最容易错的地方：
 *
 * 1. **导出的参数必须与列表完全一致** —— 这是「导出 = 屏幕所见」的承诺。
 *    若哪天给列表加了新筛选却忘了给导出加，用户会以为导出的全仓数据
 *    都属于当前筛的那个模块。
 * 2. **图表点击必须回传完整模块名 / 桶标识** —— 回传显示名（剥过前缀的）
 *    会筛不到任何东西；回传显示文本（`5月`）无法反推年份。
 */

// ---------------------------------------------------------------- 查询串拼装


describe("buildFilterQuery —— 列表与导出共用", () => {
  it("拼出全部筛选条件", () => {
    const q = buildFilterQuery({
      sort: "time_desc",
      risk_level: "HIGH",
      module: ["org.eclipse.jgit"],
      period: ["2026-05"],
      granularity: "month",
    });

    const params = new URLSearchParams(q);
    expect(params.get("sort")).toBe("time_desc");
    expect(params.get("risk_level")).toBe("HIGH");
    expect(params.get("module")).toBe("org.eclipse.jgit");
    expect(params.get("period")).toBe("2026-05");
    expect(params.get("granularity")).toBe("month");
  });

  it("period 必须自带 granularity，否则周桶会被当月度解析而失败", () => {
    const params = new URLSearchParams(buildFilterQuery({ period: ["2026-W18"] }));

    // 未显式给粒度时兜底成 month —— 但关键是**一定有这个键**，
    // 不能只发 period 让后端猜
    expect(params.get("granularity")).toBe("month");
  });

  it("空数组不发参数", () => {
    const q = buildFilterQuery({ module: [], period: [] });
    expect(q).toBe("");
  });

  it("多个模块重复写同名参数，不能只留最后一个", () => {
    // 用 set 而不是 append 时，三个模块只会剩下最后一个。
    // 这种错在界面上完全看不出来（控件里三个值都在选），
    // 只有比对条数时才会发现「选三个模块和选一个模块结果一样」。
    const params = new URLSearchParams(
      buildFilterQuery({
        module: ["org.eclipse.jgit", "org.eclipse.jgit.pgm", "lib"],
      }),
    );

    expect(params.getAll("module")).toEqual([
      "org.eclipse.jgit",
      "org.eclipse.jgit.pgm",
      "lib",
    ]);
  });

  it("多个时间桶重复写同名参数", () => {
    const params = new URLSearchParams(
      buildFilterQuery({ period: ["2026-05", "2026-06"], granularity: "month" }),
    );

    expect(params.getAll("period")).toEqual(["2026-05", "2026-06"]);
    expect(params.get("granularity")).toBe("month");
  });

  it("列表查询串 = 筛选 + 分页", () => {
    const params = new URLSearchParams(
      buildListQuery({ module: ["lib"], period: ["2026-05"], page: 3, size: 50 }),
    );

    expect(params.get("module")).toBe("lib");
    expect(params.get("period")).toBe("2026-05");
    expect(params.get("page")).toBe("3");
    expect(params.get("size")).toBe("50");
  });

  it("分页参数不出现在纯筛选串里（导出不分页）", () => {
    const filters = buildFilterQuery({ module: ["lib"], page: 3, size: 50 });
    const params = new URLSearchParams(filters);

    expect(params.get("page")).toBeNull();
    expect(params.get("size")).toBeNull();
  });
});

// ---------------------------------------------------------------- 图表点击


const captured: { option?: Record<string, unknown>; events?: Record<string, unknown> } = {};

vi.mock("echarts-for-react/lib/core", () => ({
  default: ({
    option,
    onEvents,
  }: {
    option: Record<string, unknown>;
    onEvents?: Record<string, unknown>;
  }) => {
    captured.option = option;
    captured.events = onEvents;
    return <div data-testid="echarts-stub" />;
  },
}));

vi.mock("../components/charts/echarts", () => ({ echarts: {} }));

beforeEach(() => {
  captured.option = undefined;
  captured.events = undefined;
});

afterEach(() => {
  cleanup();
});

function point(period: string, commits: number): TrendPoint {
  return { period, commits, defect_commits: 0, defect_rate: 0, high_risk_commits: 0 } as TrendPoint;
}

function moduleItem(module: string, commits: number): ModuleRiskItem {
  return { module, commits, high_risk_commits: 0, high_risk_share: 0 };
}

/** 触发替身捕获到的 click 事件。 */
function fireClick(dataIndex: number) {
  const handler = captured.events?.click as ((p: { dataIndex: number }) => void) | undefined;
  if (!handler) throw new Error("图表未注册 click 回调");
  handler({ dataIndex });
}

describe("DefectRateChart —— 下钻回传桶标识", () => {
  it("点击某点回传原始桶标识，不是显示用的缩写", () => {
    const onSelect = vi.fn();
    const points = [point("2026-04", 10), point("2026-05", 20)];
    render(<DefectRateChart points={points} onSelectPeriod={onSelect} />);

    fireClick(1);

    // 横轴显示的是 `5月`，但回传必须是 `2026-05`：
    // 没有年份就无法确定筛选范围
    expect(onSelect).toHaveBeenCalledWith("2026-05");
  });

  it("周粒度的桶标识原样回传", () => {
    const onSelect = vi.fn();
    render(<DefectRateChart points={[point("2026-W18", 5)]} onSelectPeriod={onSelect} />);

    fireClick(0);

    expect(onSelect).toHaveBeenCalledWith("2026-W18");
  });

  it("未提供回调时不注册 click（避免无意义的空转）", () => {
    render(<DefectRateChart points={[point("2026-05", 20)]} />);
    expect(captured.events).toBeUndefined();
  });
});

describe("ModuleDistributionChart —— 下钻回传完整模块名", () => {
  it("回传完整包名，不是剥过前缀的显示名", () => {
    const onSelect = vi.fn();
    render(
      <ModuleDistributionChart
        modules={[moduleItem("org.eclipse.jgit.ssh.apache", 43)]}
        onSelectModule={onSelect}
      />,
    );

    fireClick(0);

    // 显示名是 `ssh.apache`，但筛选必须用完整名——
    // `ssh.apache` 在后端不是任何提交的模块名，筛不到东西
    expect(onSelect).toHaveBeenCalledWith("org.eclipse.jgit.ssh.apache");
  });

  it("点击下标要映射回反转后的数组", () => {
    // 图表把 modules 反转后渲染（类目轴自下而上），
    // 所以 dataIndex 0 对应**原数组最后一个**
    const modules = [
      moduleItem("a.top", 300),
      moduleItem("b.middle", 200),
      moduleItem("c.bottom", 100),
    ];
    const onSelect = vi.fn();
    render(<ModuleDistributionChart modules={modules} onSelectModule={onSelect} />);

    fireClick(0);
    expect(onSelect).toHaveBeenCalledWith("c.bottom");

    fireClick(2);
    expect(onSelect).toHaveBeenCalledWith("a.top");
  });

  it("未提供回调时不注册 click", () => {
    render(<ModuleDistributionChart modules={[moduleItem("a.b", 10)]} />);
    expect(captured.events).toBeUndefined();
  });
});
