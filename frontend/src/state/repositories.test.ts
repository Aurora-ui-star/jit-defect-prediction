// @vitest-environment jsdom
import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Repository } from "../api/types";

const { fetchRepositories } = vi.hoisted(() => ({ fetchRepositories: vi.fn() }));

vi.mock("../api/repositories", () => ({ fetchRepositories }));

import { loadRepositories, useRepositories } from "./repositories";
import { resetConsole } from "../test/consoleTestUtils";

function repo(id: number): Repository {
  return {
    id,
    url: `https://github.com/example/repo-${id}.git`,
    default_branch: "main",
    max_commits: 500,
    status: "DONE",
    commits: 10,
    high_risk_commits: 1,
    created_at: "2026-11-01T00:00:00+00:00",
    last_analyzed_at: null,
    stage: null,
    progress_done: 0,
    progress_total: null,
    progress_percent: null,
    progress_updated_at: null,
    threshold: null,
  } as Repository;
}

function page(items: Repository[], total: number) {
  return { total, page: 1, size: 100, items };
}

beforeEach(() => {
  resetConsole();
  fetchRepositories.mockReset();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("仓库列表 store", () => {
  it("超过单页上限时按 total 翻页取全量，而不是只拿前 100 个", async () => {
    const all = Array.from({ length: 250 }, (_, index) => repo(index + 1));
    fetchRepositories
      .mockResolvedValueOnce(page(all.slice(0, 100), 250))
      .mockResolvedValueOnce(page(all.slice(100, 200), 250))
      .mockResolvedValueOnce(page(all.slice(200), 250));

    await loadRepositories();

    expect(fetchRepositories.mock.calls).toEqual([
      [1, 100],
      [2, 100],
      [3, 100],
    ]);

    const { result } = renderHook(() => useRepositories());
    await waitFor(() => expect(result.current.items).toHaveLength(250));
    expect(result.current.loaded).toBe(true);
    expect(result.current.items.at(-1)?.id).toBe(250);
  });

  it("翻页期间新建仓库导致重复项时按 id 去重", async () => {
    fetchRepositories
      .mockResolvedValueOnce(page([repo(1), repo(2)], 4))
      .mockResolvedValueOnce(page([repo(2), repo(3), repo(4)], 4));

    await loadRepositories();

    const { result } = renderHook(() => useRepositories());
    await waitFor(() => expect(result.current.items.map((item) => item.id)).toEqual([1, 2, 3, 4]));
  });

  it("空库时返回空列表且不重复请求", async () => {
    fetchRepositories.mockResolvedValueOnce(page([], 0));

    await loadRepositories();
    await loadRepositories();

    expect(fetchRepositories).toHaveBeenCalledTimes(1);

    const { result } = renderHook(() => useRepositories());
    await waitFor(() => expect(result.current.loaded).toBe(true));
    expect(result.current.items).toEqual([]);
    expect(result.current.error).toBeNull();
  });
});
