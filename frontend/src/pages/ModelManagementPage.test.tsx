// @vitest-environment jsdom
import { App as AntApp } from "antd";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ModelManagementPage } from "./ModelManagementPage";
import {
  currentConsoleState,
  renderWithState,
  resetConsole,
} from "../test/consoleTestUtils";

function renderPage() {
  return render(
    <AntApp>
      <ModelManagementPage />
    </AntApp>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  resetConsole();
});

/** 两个模型：一个指标齐全且生效，一个指标全空。 */
const MODELS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 2,
    items: [
      {
        id: 1,
        name: "random_forest-7-1",
        model_type: "random_forest",
        feature_set: "kamei14",
        trained_at: "2026-10-20T11:18:48",
        auc: 0.812,
        f1: 0.55,
        precision: 0.5,
        mcc: 0.31,
        recall_at_20pct_loc: 0.42,
        popt: 0.63,
        is_active: true,
        repository_id: 7,
      },
      {
        id: 2,
        name: "dnn-7-2",
        model_type: "dnn",
        feature_set: "kamei14+semantic",
        trained_at: null,
        auc: null,
        f1: null,
        precision: null,
        mcc: null,
        recall_at_20pct_loc: null,
        popt: null,
        is_active: false,
        repository_id: 7,
      },
    ],
  },
};

const PAIRED_MODELS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 4,
    items: [
      {
        id: 1,
        name: "logistic-7-1",
        model_type: "logistic",
        feature_set: "kamei14",
        trained_at: "2026-11-06T08:25:00",
        auc: 0.7,
        f1: 0.5,
        precision: 0.5,
        mcc: 0.3,
        recall_at_20pct_loc: 0.3,
        popt: 0.5,
        is_active: true,
      },
      {
        id: 2,
        name: "logistic-7-9",
        model_type: "logistic",
        feature_set: "kamei14+semantic",
        trained_at: "2026-11-07T08:25:00",
        auc: 0.75,
        f1: 0.53,
        precision: 0.51,
        mcc: 0.34,
        recall_at_20pct_loc: 0.35,
        popt: 0.55,
        is_active: false,
      },
      {
        id: 3,
        name: "dnn-7-5",
        model_type: "dnn",
        feature_set: "kamei14",
        trained_at: "2026-11-07T09:25:00",
        auc: 0.78,
        f1: 0.57,
        precision: 0.55,
        mcc: 0.38,
        recall_at_20pct_loc: 0.36,
        popt: 0.58,
        is_active: false,
      },
      {
        id: 4,
        name: "logistic-7-0",
        model_type: "logistic",
        feature_set: "kamei14+semantic",
        trained_at: "2026-11-05T08:25:00",
        auc: 0.6,
        f1: 0.45,
        precision: 0.45,
        mcc: 0.2,
        recall_at_20pct_loc: 0.2,
        popt: 0.4,
        is_active: false,
      },
    ],
  },
};

const HISTORY_MODELS = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: {
    total: 3,
    items: [
      {
        ...MODELS.data.items[0],
        id: 21,
        name: "logistic-7-old",
        model_type: "logistic",
        trained_at: "2026-10-01T08:00:00",
      },
      {
        ...MODELS.data.items[0],
        id: 22,
        name: "logistic-7-new",
        model_type: "logistic",
        trained_at: "2026-11-01T08:00:00",
      },
      {
        ...MODELS.data.items[1],
        id: 23,
        name: "dnn-7-semantic",
        trained_at: "2026-11-01T08:00:00",
      },
    ],
  },
};

function stubApi(models: unknown = MODELS, activateFails = false): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string, init: RequestInit = {}) => {
    const path = String(url);
    calls.push(`${init.method ?? "GET"} ${path}`);

    if (path.includes("/activate")) {
      return Promise.resolve({
        ok: !activateFails,
        status: activateFails ? 404 : 200,
        json: () =>
          Promise.resolve(
            activateFails
              ? {
                  code: "MODEL_RUN_NOT_FOUND",
                  message: "模型不存在",
                  data: null,
                  traceId: "t",
                }
              : { code: 0, message: "ok", data: {}, traceId: "t" },
          ),
      } as unknown as Response);
    }

    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(models),
    } as unknown as Response);
  });
  return calls;
}

describe("模型管理页", () => {
  it("列出全部模型，算法显示中文名而不是后端键名", async () => {
    stubApi();
    renderPage();

    expect(await screen.findByText("随机森林")).toBeTruthy();
    expect(screen.getByText("深度神经网络")).toBeTruthy();
    expect(screen.queryByText("random_forest")).toBeNull();
  });

  it("默认每个算法与特征集只显示最新版本，可展开历史", async () => {
    stubApi(HISTORY_MODELS);
    renderPage();

    expect(await screen.findByText("logistic-7-new")).toBeTruthy();
    expect(screen.queryByText("logistic-7-old")).toBeNull();
    expect(screen.getByText(/隐藏 1 条/)).toBeTruthy();

    fireEvent.click(screen.getByRole("switch", { name: "显示历史全部模型" }));

    expect(await screen.findByText("logistic-7-old")).toBeTruthy();
  });

  it("指标为空显示「—」，不显示成 0", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");
    // 第 2 个模型 6 个指标全空
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(6);
    expect(screen.getAllByText("0.812").length).toBeGreaterThanOrEqual(1);
  });

  it("默认模型有标记，且不提供「设为默认」入口", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");
    expect(screen.getByText("默认")).toBeTruthy();
    // 只有非默认的 dnn 有「设为仓库默认」
    expect(screen.getAllByRole("button", { name: "设为仓库默认" })).toHaveLength(1);
  });

  it("默认模型提供下一步进入风险审查", async () => {
    stubApi();
    resetConsole({ repo: 7 });
    renderPage();

    await screen.findByText("随机森林");
    await userEvent.click(screen.getByRole("button", { name: "查看风险提交" }));

    expect(currentConsoleState()).toMatchObject({ view: "risks", repo: 7 });
  });

  it("点击设为默认会下发对应 id 并刷新清单", async () => {
    const calls = stubApi();
    renderPage();

    await screen.findByText("随机森林");
    await userEvent.click(screen.getByRole("button", { name: "设为仓库默认" }));

    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.includes("PUT") && c.includes("/models/2/activate"),
        ),
      ).toBe(true),
    );
    // 切换后重新拉清单，而不是本地打补丁
    await waitFor(() =>
      expect(calls.filter((c) => c.endsWith("/models")).length).toBeGreaterThan(
        1,
      ),
    );
  });

  it("切换失败时给出可读原因", async () => {
    stubApi(MODELS, true);
    renderPage();

    await screen.findByText("随机森林");
    await userEvent.click(screen.getByRole("button", { name: "设为仓库默认" }));

    expect(await screen.findByText(/模型不存在/)).toBeTruthy();
  });

  it("勾选不足两个时给出提示而不是空对比表", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");
    expect(screen.getByText(/勾选两个及以上模型即可横向对比/)).toBeTruthy();
  });

  it("勾选两个模型后展示「指标 × 模型」对比表", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");
    // 用 data-row-key 精确定位数据行，避免把表头的全选框算进来
    const rows = document.querySelectorAll("tr[data-row-key]");
    expect(rows.length).toBe(2);
    for (const row of Array.from(rows)) {
      await userEvent.click(
        row.querySelector(".ant-checkbox-input") as HTMLElement,
      );
    }

    // 对比表用自定义 table，从表头文本确认存在两列模型
    await waitFor(() =>
      expect(document.querySelectorAll(".compare-table thead th").length).toBe(
        3,
      ),
    );
    const headers = Array.from(
      document.querySelectorAll(".compare-table thead th"),
    ).map((th) => th.textContent ?? "");
    expect(headers.length).toBe(3); // 指标 + 2 个模型
    expect(headers[1]).toContain("随机森林");
    expect(headers[2]).toContain("深度神经网络");
  });

  it("生效模型禁止删除，非生效模型删除前说明影响", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");
    const deletes = screen.getAllByRole("button", { name: "删除" });
    expect(deletes.length).toBe(2);
    expect((deletes[0] as HTMLButtonElement).disabled).toBe(true);
    expect((deletes[1] as HTMLButtonElement).disabled).toBe(false);

    await userEvent.click(deletes[1]);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/预测结果/)).toBeTruthy();
    expect(within(dialog).getByText(/无法恢复/)).toBeTruthy();
  });

  it("空清单给出空态与去训练页入口", async () => {
    const onGoTraining = vi.fn();
    stubApi({
      code: 0,
      message: "ok",
      traceId: "t",
      data: { total: 0, items: [] },
    });
    render(
      <AntApp>
        <ModelManagementPage onGoTraining={onGoTraining} />
      </AntApp>,
    );

    expect(await screen.findByText(/还没有已训练模型/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "去训练页" }));
    expect(onGoTraining).toHaveBeenCalledTimes(1);
  });

  it("未传训练页回调时仍可跳转到训练页", async () => {
    stubApi({
      code: 0,
      message: "ok",
      traceId: "t",
      data: { total: 0, items: [] },
    });
    renderPage();

    await screen.findByText(/还没有已训练模型/);
    await userEvent.click(screen.getByRole("button", { name: "去训练页" }));
    expect(new URLSearchParams(window.location.search).get("view")).toBe(
      "training",
    );
  });

  it("演示模式展示 8 个算法 × 2 类特征集且不请求模型接口", async () => {
    const calls = stubApi();
    renderWithState(
      <AntApp>
        <ModelManagementPage />
      </AntApp>,
      { demo: true },
    );

    expect(await screen.findByText("xgboost-7-3")).toBeTruthy();
    expect(screen.getByText(/共 16 个模型/)).toBeTruthy();
    expect(screen.getAllByText("可对比")).toHaveLength(8);
    expect(screen.queryByText("单侧")).toBeNull();
    expect(calls.filter((call) => call.endsWith("/models"))).toHaveLength(0);
  });

  it("按算法配对两类特征集并展示指标差值（8.1）", async () => {
    stubApi(PAIRED_MODELS);
    renderPage();

    const logistic = await screen.findByRole("article", {
      name: "逻辑回归 特征集对比",
    });
    expect(within(logistic).getByText("可对比")).toBeTruthy();
    expect(within(logistic).getByText("0.700")).toBeTruthy();
    expect(within(logistic).getByText("0.750")).toBeTruthy();
    expect(within(logistic).getAllByText("+0.050")).toHaveLength(3);
    expect(within(logistic).getByText("+0.030")).toBeTruthy();
    expect(within(logistic).queryByText("0.600")).toBeNull();
  });

  it("缺少语义特征一侧时保留专家结果并标注未参与对比", async () => {
    stubApi(PAIRED_MODELS);
    renderPage();

    const dnn = await screen.findByRole("article", {
      name: "深度神经网络 特征集对比",
    });
    expect(within(dnn).getByText("单侧")).toBeTruthy();
    expect(within(dnn).getByText("0.780")).toBeTruthy();
    expect(within(dnn).getByText(/专家 \+ 语义：未参与对比/)).toBeTruthy();
    expect(within(dnn).getAllByText("—").length).toBeGreaterThanOrEqual(6);
  });

  it("勾选两个指标后表格只显示这两列（C2）", async () => {
    stubApi();
    render(<ModelManagementPage />);

    await screen.findByText("随机森林");

    const metricHeaders = () =>
      Array.from(document.querySelectorAll(".ant-table-thead th")).map(
        (th) => th.textContent ?? "",
      );

    // 默认全选：6 个指标列头都在
    expect(metricHeaders()).toEqual(
      expect.arrayContaining([
        "AUC",
        "F1",
        "Precision",
        "MCC",
        "Recall@20%LOC",
        "Popt",
      ]),
    );

    // 取消勾选除 AUC、MCC 外的 4 个指标
    for (const name of ["F1", "Precision", "Recall@20%LOC", "Popt"]) {
      await userEvent.click(screen.getByRole("checkbox", { name }));
    }

    const after = metricHeaders();
    expect(after).toContain("AUC");
    expect(after).toContain("MCC");
    expect(after).not.toContain("F1");
    expect(after).not.toContain("Precision");
    expect(after).not.toContain("Recall@20%LOC");
    expect(after).not.toContain("Popt");
  });
});
