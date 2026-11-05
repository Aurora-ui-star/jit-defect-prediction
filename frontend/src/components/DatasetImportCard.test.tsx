// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import * as datasetsApi from "../api/datasets";
import { DatasetImportCard } from "./DatasetImportCard";

vi.mock("../api/datasets", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/datasets")>();
  return { ...actual, importDataset: vi.fn() };
});

const importMock = vi.mocked(datasetsApi.importDataset);

afterEach(() => {
  cleanup();
  importMock.mockReset();
});

describe("DatasetImportCard", () => {
  it("导入成功后展示来源、标签口径、样本数与质量结论", async () => {
    importMock.mockResolvedValue({
      dataset_key: "kamei2013_jit",
      name: "Kamei JIT (2013)",
      source_url: "https://doi.org/10.1109/TSE.2012.70",
      label_scheme: "is_buggy：1=引入缺陷，0=未引入",
      sample_count: 128,
      quality_note: "导入 128 条样本；去重 3 条重复提交",
      imported_at: "2026-11-01T10:00:00",
    });

    render(<DatasetImportCard />);
    fireEvent.click(screen.getByRole("button", { name: "导入数据集" }));

    await waitFor(() => expect(screen.getByText("128")).toBeTruthy());
    expect(screen.getByText("https://doi.org/10.1109/TSE.2012.70")).toBeTruthy();
    expect(screen.getByText("is_buggy：1=引入缺陷，0=未引入")).toBeTruthy();
    expect(screen.getByText("导入 128 条样本；去重 3 条重复提交")).toBeTruthy();
    expect(importMock).toHaveBeenCalledWith({ dataset_key: "kamei2013_jit" });
  });

  it("重复导入时给出可操作提示而不是原始错误码", async () => {
    importMock.mockRejectedValue(new ApiError("DATASET_ALREADY_IMPORTED", "已登记"));

    render(<DatasetImportCard />);
    fireEvent.click(screen.getByRole("button", { name: "导入数据集" }));

    await waitFor(() => expect(screen.getByText(/已经导入过/)).toBeTruthy());
  });

  it("质量校验失败时提示检查 datasets 目录与列名", async () => {
    importMock.mockRejectedValue(new ApiError("DATASET_QUALITY_CHECK_FAILED", "文件不存在"));

    render(<DatasetImportCard />);
    fireEvent.click(screen.getByRole("button", { name: "导入数据集" }));

    await waitFor(() => expect(screen.getByText(/datasets\/ 目录/)).toBeTruthy());
  });
});
