// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as commitsApi from "../api/commits";
import type { LocalizationResponse } from "../api/types";
import { SourceDiffViewer } from "./SourceDiffViewer";

vi.mock("../api/commits", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/commits")>();
  return { ...actual, fetchCommitDiff: vi.fn() };
});

const fetchDiffMock = vi.mocked(commitsApi.fetchCommitDiff);

const LOCALIZATION: LocalizationResponse = {
  commit_hash: "abc1234",
  available: true,
  note: "提示性排序",
  reason: null,
  lines: [
    { file: "src/core.py", line: 12, score: 0.91, level: "HIGH" },
    { file: "src/core.py", line: 13, score: 0.5, level: "MEDIUM" },
  ],
};

afterEach(() => {
  cleanup();
  fetchDiffMock.mockReset();
});

describe("SourceDiffViewer", () => {
  it("没有定位结果时提示先定位，不猜文件", () => {
    render(
      <SourceDiffViewer
        commitHash="abc1234"
        localization={{ ...LOCALIZATION, available: false, lines: [] }}
      />,
    );
    expect(screen.getByText(/先定位可疑行/)).toBeTruthy();
    expect(fetchDiffMock).not.toHaveBeenCalled();
  });

  it("按定位文件加载 diff，并用等级标出可疑行", async () => {
    fetchDiffMock.mockResolvedValue({
      commit_hash: "abc1234",
      file: "src/core.py",
      available: true,
      reason: null,
      lines: [
        { line: 11, type: "context", content: "def run():", in_change: false },
        { line: 12, type: "add", content: "    risky_call()", in_change: true },
        { line: 13, type: "add", content: "    another_call()", in_change: true },
      ],
    });

    render(<SourceDiffViewer commitHash="abc1234" localization={LOCALIZATION} />);

    expect(await screen.findByText("risky_call()")).toBeTruthy();
    expect(fetchDiffMock).toHaveBeenCalledWith("abc1234", "src/core.py", undefined);
    const line = screen.getByText("risky_call()").closest(".source-line");
    expect(line?.classList.contains("level-HIGH")).toBe(true);
  });

  it("diff 缺失时展示后端原因而不是空白", async () => {
    fetchDiffMock.mockResolvedValue({
      commit_hash: "abc1234",
      file: "src/core.py",
      available: false,
      reason: "该提交没有 diff 记录，请重新分析仓库后重试",
      lines: [],
    });
    render(<SourceDiffViewer commitHash="abc1234" localization={LOCALIZATION} />);

    expect(await screen.findByText(/重新分析仓库/)).toBeTruthy();
  });

  it("请求失败时可重试", async () => {
    fetchDiffMock.mockRejectedValueOnce(new Error("network down")).mockResolvedValueOnce({
      commit_hash: "abc1234",
      file: "src/core.py",
      available: true,
      reason: null,
      lines: [{ line: 12, type: "context", content: "ok", in_change: false }],
    });
    render(<SourceDiffViewer commitHash="abc1234" localization={LOCALIZATION} />);

    expect(await screen.findByText(/network down/)).toBeTruthy();
    screen.getByRole("button", { name: "重试" }).click();
    await waitFor(() => expect(screen.getByText("ok")).toBeTruthy());
  });
});
