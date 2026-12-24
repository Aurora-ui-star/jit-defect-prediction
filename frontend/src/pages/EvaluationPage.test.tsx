// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithState } from "../test/consoleTestUtils";

import { EvaluationPage } from "./EvaluationPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const REPOSITORY = {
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
  defect_threshold: 0.5,
  threshold: 0.5,
};

const REPOSITORIES = {
  code: 0,
  message: "ok",
  traceId: "t",
  data: { total: 1, page: 1, size: 100, items: [REPOSITORY] },
};

const REPO_MODEL = {
  id: 11,
  name: "logistic-7-11",
  model_type: "logistic",
  feature_set: "kamei14",
  trained_at: "2026-11-01T08:00:00",
  auc: 0.88,
  f1: 0.61,
  precision: 0.57,
  recall: 0.66,
  mcc: 0.5,
  recall_at_20pct_loc: 0.44,
  popt: 0.33,
  threshold: 0.5,
  is_active: true,
  repository_id: 7,
  evaluated_at: "2026-11-01T08:00:00" as string | null,
};

const GLOBAL_MODEL = {
  ...REPO_MODEL,
  id: 3,
  name: "logistic-global-3",
  auc: 0.79,
  f1: 0.52,
  precision: 0.5,
  recall: 0.55,
  mcc: 0.4,
  threshold: 0.5,
  is_active: true,
  repository_id: null,
};

const DEEP_MODEL = {
  ...REPO_MODEL,
  id: 12,
  name: "dnn-7-12",
  model_type: "dnn",
  feature_set: "kamei14+semantic",
  auc: 0.83,
};

const OLDER_REPO_MODEL = {
  ...REPO_MODEL,
  id: 10,
  name: "logistic-7-10",
  trained_at: "2026-10-31T08:00:00",
  auc: 0.81,
};

function stubApi(models = [REPO_MODEL, GLOBAL_MODEL]) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    const path = String(url);
    calls.push(`${init?.method ?? "GET"} ${path}`);
    let payload: unknown = { code: 0, message: "ok", traceId: "t", data: null };
    if (path.includes("/evaluate")) {
      payload = {
        code: 0,
        message: "ok",
        traceId: "t",
        data: {
          model_run_id: 11,
          evaluated_at: "2026-12-04T10:00:00",
          threshold: 0.5,
          samples: 30,
          metrics: { auc: 0.88, f1: 0.61, precision: 0.57, recall: 0.66, mcc: 0.5 },
        },
      };
    } else if (path.includes("/threshold")) {
      payload = {
        code: 0,
        message: "ok",
        traceId: "t",
        data: { repository_id: 7, threshold: 0.7, repositories: 1, regraded: 12 },
      };
    } else if (path.includes("/models")) {
      payload = {
        code: 0,
        message: "ok",
        traceId: "t",
        data: { total: models.length, items: models },
      };
    } else if (path.includes("/repositories/7")) {
      payload = { code: 0, message: "ok", traceId: "t", data: REPOSITORY };
    } else if (path.includes("/repositories?")) {
      payload = REPOSITORIES;
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      headers: { get: () => null },
      json: () => Promise.resolve(payload),
      text: () => Promise.resolve(""),
    } as unknown as Response);
  });
  return { calls };
}

describe("评估页 —— 指标勾选与模型来源", () => {
  it("默认只看本仓库模型，切到全局模型后展示全局模型", async () => {
    stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    expect(await screen.findByText("逻辑回归 · 11")).toBeTruthy();
    // 仓库模型来源下不再混入全局模型
    expect(screen.queryByText("逻辑回归 · global-3")).toBeNull();
    expect(screen.getByText("本仓库模型")).toBeTruthy();

    fireEvent.click(screen.getByRole("radio", { name: "全局模型" }));
    expect(await screen.findByText("逻辑回归 · global-3")).toBeTruthy();
    expect(screen.getAllByText("全局模型").length).toBeGreaterThan(0);
    expect(screen.getByRole("columnheader", { name: "特征集" })).toBeTruthy();
  });

  it("勾选变化只裁剪列，不再额外请求模型接口", async () => {
    const { calls } = stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("逻辑回归 · 11");
    const before = calls.filter((path) => path.includes("/models")).length;

    fireEvent.click(screen.getByRole("checkbox", { name: "Precision" }));

    expect(screen.queryByRole("columnheader", { name: /^Precision/ })).toBeNull();
    expect(screen.getByRole("columnheader", { name: /^AUC/ })).toBeTruthy();
    // Recall 由后端按阈值实时重算，始终作为固定列展示
    // 列头带问号解释，可访问名含「说明：…」，因此用正则匹配前缀
    expect(
      screen.getByRole("columnheader", { name: /^Recall（阈值）/ }),
    ).toBeTruthy();
    expect(calls.filter((path) => path.includes("/models")).length).toBe(before);
  });

  it("「语义特征增益」卡片已按需求下架，不再出现在评估页", async () => {
    stubApi([
      { ...REPO_MODEL, id: 21, name: "logistic-7-21", auc: 0.7 },
      {
        ...REPO_MODEL,
        id: 22,
        name: "logistic-7-22",
        feature_set: "kamei14+semantic",
        auc: 0.75,
      },
    ]);
    renderWithState(<EvaluationPage />, { repo: 7 });
    await screen.findAllByText(/逻辑回归/);

    // 该卡片只讲「加了语义特征提升多少」，评审员普遍反馈看不懂，已移除
    expect(screen.queryByRole("article", { name: /特征集对比$/ })).toBeNull();
  });

  it("勾选两个模型后在评估页横向对比", async () => {
    stubApi([REPO_MODEL, DEEP_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("逻辑回归 · 11");
    expect(screen.getByText("请选择至少 2 个模型进行对比。")).toBeTruthy();

    const rows = document.querySelectorAll("tr[data-row-key]");
    for (const row of Array.from(rows)) {
      await userEvent.click(
        row.querySelector(".ant-checkbox-input") as HTMLElement,
      );
    }

    await waitFor(() =>
      expect(document.querySelectorAll(".compare-table thead th").length).toBe(
        3,
      ),
    );
  });

  it("展示训练时间列与操作列，阈值统一在顶部调整", async () => {
    stubApi([REPO_MODEL, DEEP_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("逻辑回归 · 11");
    // 合并模型管理后：表格里给的是「训练时间」与「操作」，
    // 阈值不再逐行重复展示（同一个仓库只有一个阈值，重复 N 遍没有信息量）
    expect(screen.getByRole("columnheader", { name: "训练时间" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "操作" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "评估阈值" })).toBeNull();
  });

  it("手动切换入口已移除，每行只剩删除且都能点", async () => {
    // 一个当前最优、一个不是：用来验证「最优」不再阻止删除
    stubApi([
      { ...REPO_MODEL, id: 31, name: "logistic-7-31", is_active: true, trained_at: "2026-11-03T08:00:00" },
      {
        ...REPO_MODEL,
        id: 32,
        name: "dnn-7-32",
        model_type: "dnn",
        is_active: false,
        trained_at: "2026-11-03T08:00:00",
      },
    ]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findAllByText(/逻辑回归/);
    // 手动切换入口已删除：预测用什么模型由预测页决定，这里不再提供指定
    expect(screen.queryByRole("button", { name: /设为默认|已默认/ })).toBeNull();

    // 删除对每一行都可用，包括当前最优那条：
    // 否则删掉手动切换后就再也删不掉最优模型，形成死锁
    const deletes = screen.getAllByRole("button", { name: "删除" });
    expect(deletes.length).toBe(2);
    expect(deletes.every((btn) => !(btn as HTMLButtonElement).disabled)).toBe(true);
  });

  it("最优模型用「最优」标签标出，并说明由训练自动选出", async () => {
    stubApi([{ ...REPO_MODEL, id: 31, name: "logistic-7-31", is_active: true }]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findAllByText(/逻辑回归/);
    expect(screen.getByText("最优")).toBeTruthy();
    // 「默认」这个说法会让人以为可以手动指定，已经不用
    expect(screen.queryByText("默认")).toBeNull();
  });

  it("默认每个算法与特征集只展示最新一条，可切换查看历史", async () => {
    stubApi([REPO_MODEL, OLDER_REPO_MODEL, GLOBAL_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    expect(await screen.findByText("逻辑回归 · 11")).toBeTruthy();
    expect(screen.queryByText("逻辑回归 · 10")).toBeNull();

    fireEvent.click(screen.getByRole("switch", { name: "显示历史全部模型" }));

    expect(await screen.findByText("逻辑回归 · 10")).toBeTruthy();
  });

  it("支持按算法类别和特征集筛选模型", async () => {
    stubApi([REPO_MODEL, DEEP_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    expect(await screen.findByText("逻辑回归 · 11")).toBeTruthy();
    expect(screen.getByText("深度神经网络 · 12")).toBeTruthy();

    fireEvent.click(screen.getByText("深度学习"));
    await waitFor(() => expect(screen.queryByText("逻辑回归 · 11")).toBeNull());
    expect(screen.getByText("深度神经网络 · 12")).toBeTruthy();

    fireEvent.click(screen.getByText("Kamei 14 维"));
    await waitFor(() => expect(screen.queryByText("深度神经网络 · 12")).toBeNull());
  });

  it("未评估的模型指标显示「待评估」，点「开始评估」才去算", async () => {
    // evaluated_at 为空 = 还没在评估页确认过
    stubApi([{ ...REPO_MODEL, id: 11, name: "logistic-7-11", evaluated_at: null }]);
    const { calls } = stubApi([
      { ...REPO_MODEL, id: 11, name: "logistic-7-11", evaluated_at: null },
    ]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findAllByText(/逻辑回归/);
    // 指标列不显示数字，而是「待评估」——它和「评估了但算不出来」是两件事
    expect(screen.getAllByText("待评估").length).toBeGreaterThan(0);

    await userEvent.click(screen.getByRole("button", { name: "开始评估" }));

    // 评估是一次显式动作，必须真的打到接口上
    await waitFor(() => {
      expect(calls.some((call) => call.includes("/models/11/evaluate"))).toBe(true);
    });
  });

  it("勾选多个模型后可用批量评估按钮一次性评估", async () => {
    const { calls } = stubApi([REPO_MODEL, DEEP_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("逻辑回归 · 11");
    const batchButton = screen.getByRole("button", { name: /批量评估/ });
    expect((batchButton as HTMLButtonElement).disabled).toBe(true);

    const rows = document.querySelectorAll("tr[data-row-key]");
    expect(rows.length).toBe(2);
    for (const row of Array.from(rows)) {
      await userEvent.click(
        row.querySelector(".ant-checkbox-input") as HTMLElement,
      );
    }

    const enabledButton = await screen.findByRole("button", {
      name: /批量评估（2）/,
    });
    await userEvent.click(enabledButton);

    await waitFor(() => {
      expect(calls.some((call) => call.includes("/models/11/evaluate"))).toBe(true);
      expect(calls.some((call) => call.includes("/models/12/evaluate"))).toBe(true);
    });
  });

  it("保存阈值后提示重算预测与模型指标，并重新拉取指标", async () => {
    const { calls } = stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("逻辑回归 · 11");
    const before = calls.filter((path) => path.includes("/models")).length;

    const input = screen.getByRole("spinbutton", { name: "缺陷阈值" });
    await userEvent.clear(input);
    await userEvent.type(input, "0.7");
    fireEvent.click(screen.getByRole("button", { name: "保存阈值" }));

    // 成功提示是浮层（message.success），测试里不等它——
    // 真正要保证的是「保存后指标会重拉」，指标不重拉页面就会显示旧值
    await waitFor(() => {
      expect(calls.filter((path) => path.includes("/models")).length).toBeGreaterThan(before);
    });
  });

  it("点指标列头的问号只展开解释，不会顺带触发列排序", async () => {
    stubApi([REPO_MODEL, DEEP_MODEL]);
    renderWithState(<EvaluationPage />, { repo: 7 });
    await screen.findAllByText(/逻辑回归/);

    const ths = Array.from(document.querySelectorAll("thead th")) as HTMLElement[];
    const aucTh = ths.find((th) => (th.textContent ?? "").startsWith("AUC"));
    expect(aucTh).toBeTruthy();
    // 前提：这一列本身可排序（否则测不出冲突）
    expect(aucTh!.className).toContain("ant-table-column-has-sorters");

    const help = aucTh!.querySelector("button.help-tip");
    expect(help).toBeTruthy();
    await userEvent.click(help as HTMLElement);

    // 点问号不应改变排序状态：否则用户只想看解释，表格顺序却被改了
    expect(aucTh!.getAttribute("aria-sort")).toBeNull();

    // 对照组：直接点列头确实会排序，证明上面的断言不是「怎么点都不排」
    await userEvent.click(aucTh!);
    expect(aucTh!.getAttribute("aria-sort")).toBe("ascending");
  });

  it("提供缺陷阈值滑块", async () => {
    stubApi();
    renderWithState(<EvaluationPage />, { repo: 7 });

    await screen.findByText("逻辑回归 · 11");
    expect(screen.getByRole("slider", { name: "缺陷阈值滑块" })).toBeTruthy();
  });

  it("没有仓库时把阈值保存到账号级设置（U27），不再报无法保存", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      const path = String(url);
      calls.push(`${init?.method ?? "GET"} ${path}`);
      let payload: unknown = { code: 0, message: "ok", traceId: "t", data: null };
      if (path.includes("/me/threshold")) {
        payload = {
          code: 0,
          message: "ok",
          traceId: "t",
          data: { threshold: 0.7, repositories: 0, regraded: 0 },
        };
      } else if (path.includes("/datasets")) {
        payload = { code: 0, message: "ok", traceId: "t", data: { total: 0, items: [] } };
      } else if (path.includes("/models")) {
        payload = { code: 0, message: "ok", traceId: "t", data: { total: 0, items: [] } };
      } else if (path.includes("/repositories?")) {
        payload = {
          code: 0,
          message: "ok",
          traceId: "t",
          data: { total: 0, page: 1, size: 100, items: [] },
        };
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: () => null },
        json: () => Promise.resolve(payload),
        text: () => Promise.resolve(""),
      } as unknown as Response);
    });

    renderWithState(<EvaluationPage />, { repo: null });

    const input = await screen.findByRole("spinbutton", { name: "缺陷阈值" });
    await userEvent.clear(input);
    await userEvent.type(input, "0.7");
    fireEvent.click(screen.getByRole("button", { name: "保存阈值" }));

    await waitFor(() => {
      expect(calls.some((call) => call.includes("/me/threshold"))).toBe(true);
    });
    // 不再出现「无法保存阈值」的错误提示
    expect(screen.queryByText(/无法保存阈值/)).toBeNull();
  });
});
