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

    expect(await screen.findByText("逻辑回归 · new")).toBeTruthy();
    expect(screen.queryByText("逻辑回归 · old")).toBeNull();
    expect(screen.getByText(/隐藏 1 条/)).toBeTruthy();

    fireEvent.click(screen.getByRole("switch", { name: "显示历史全部模型" }));

    expect(await screen.findByText("逻辑回归 · old")).toBeTruthy();
  });

  it("指标为空显示「—」，不显示成 0", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");
    // 模型管理只保留 AUC 一列，缺失值统一显示「—」而不是 0
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(1);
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

    expect(await screen.findByText("XGBoost · 3")).toBeTruthy();
    expect(screen.getByText(/共 16 个模型/)).toBeTruthy();
    expect(calls.filter((call) => call.endsWith("/models"))).toHaveLength(0);
  });

  it("只保留 AUC 一列，不再提供指标勾选", async () => {
    stubApi();
    renderPage();

    await screen.findByText("随机森林");

    const headers = Array.from(
      document.querySelectorAll(".ant-table-thead th"),
    ).map((th) => th.textContent ?? "");
    expect(headers).toContain("AUC");
    expect(headers).not.toContain("F1");
    expect(headers).not.toContain("Precision");
    expect(headers).not.toContain("MCC");
    expect(screen.queryByRole("checkbox", { name: "F1" })).toBeNull();
    expect(screen.queryByText("显示指标")).toBeNull();
  });
});
