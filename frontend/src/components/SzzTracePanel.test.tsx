// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import * as samplesApi from "../api/samples";
import { SzzTracePanel } from "./SzzTracePanel";

vi.mock("../api/samples", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/samples")>();
  return { ...actual, fetchSzzTrace: vi.fn() };
});

const fetchSzzMock = vi.mocked(samplesApi.fetchSzzTrace);

afterEach(() => {
  cleanup();
  fetchSzzMock.mockReset();
});

describe("SzzTracePanel", () => {
  it("展示修复提交链路与缺陷类型", async () => {
    fetchSzzMock.mockResolvedValue({
      commit_hash: "abc1234",
      labeled: true,
      is_defect_introducing: true,
      defect_type: "功能缺陷",
      fix_commits: [
        {
          commit_hash: "def567890123",
          committed_at: "2026-11-01T10:00:00+00:00",
          author: "Fixer",
          changed_lines: 12,
        },
      ],
    });
    render(<SzzTracePanel commitHash="abc1234" repositoryId={7} />);

    expect(await screen.findByText("功能缺陷")).toBeTruthy();
    expect(screen.getByText("def5678901")).toBeTruthy();
    expect(fetchSzzMock).toHaveBeenCalledWith("abc1234", 7);
  });

  it("未标注时给出明确空态", async () => {
    fetchSzzMock.mockResolvedValue({
      commit_hash: "abc1234",
      labeled: false,
      is_defect_introducing: null,
      defect_type: null,
      fix_commits: [],
    });
    render(<SzzTracePanel commitHash="abc1234" />);
    expect(await screen.findByText(/尚未标注/)).toBeTruthy();
  });

  it("接口失败时显示错误并可重试", async () => {
    fetchSzzMock.mockRejectedValue(new ApiError("SZZ_NOT_READY", "SZZ 数据未就绪"));
    render(<SzzTracePanel commitHash="abc1234" />);
    expect(await screen.findByText("SZZ 溯源加载失败")).toBeTruthy();
    expect(screen.getByText("SZZ 数据未就绪")).toBeTruthy();
    expect(screen.getByRole("button", { name: "重试" })).toBeTruthy();
  });
});
