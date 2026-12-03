// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import * as datasetsApi from "../api/datasets";
import { CsvUploadCard } from "./CsvUploadCard";

vi.mock("../api/datasets", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/datasets")>();
  return { ...actual, uploadDatasetCsv: vi.fn() };
});

const uploadMock = vi.mocked(datasetsApi.uploadDatasetCsv);

afterEach(() => {
  cleanup();
  uploadMock.mockReset();
});

function chooseCsv(name = "samples.csv"): Promise<void> {
  const input = screen.getByLabelText("选择 CSV 文件");
  return userEvent.upload(input, new File(["commit_hash,is_defect_introducing\n"], name, {
    type: "text/csv",
  }));
}

describe("CsvUploadCard", () => {
  it("上传成功后展示文件名、大小与质量报告", async () => {
    uploadMock.mockResolvedValue({
      dataset: {
        id: 9,
        dataset_key: "upload-1",
        name: "samples",
        source_url: null,
        label_scheme: "is_defect_introducing",
        sample_count: 8,
        quality_note: "共 10 行；有效 8；无效 1；重复 1；正例 3（37.5%）",
      },
      quality: {
        rows: 10,
        valid: 8,
        invalid: 1,
        duplicates: 1,
        positives: 3,
        quality_note: "共 10 行；有效 8；无效 1；重复 1；正例 3（37.5%）",
      },
    });

    render(<CsvUploadCard />);
    await chooseCsv();
    expect(screen.getByText(/samples.csv/)).toBeTruthy();
    // antd 会给两个汉字的按钮自动插入空格，可访问名是「上 传」
    await userEvent.click(screen.getByRole("button", { name: "上 传" }));

    await waitFor(() => expect(screen.getByText("8 条有效样本")).toBeTruthy());
    expect(screen.getByText("无效")).toBeTruthy();
    expect(screen.getByText("重复")).toBeTruthy();
    expect(screen.getByText("正例")).toBeTruthy();
    expect(uploadMock).toHaveBeenCalledTimes(1);
  });

  it("超过 100 MB 时本地拦截，不调用上传接口", async () => {
    render(<CsvUploadCard />);
    const file = new File(["small"], "huge.csv", { type: "text/csv" });
    Object.defineProperty(file, "size", { value: 101 * 1024 * 1024 });
    await userEvent.upload(screen.getByLabelText("选择 CSV 文件"), file);
    // antd 会给两个汉字的按钮自动插入空格，可访问名是「上 传」
    await userEvent.click(screen.getByRole("button", { name: "上 传" }));

    expect(screen.getByText(/超过 100 MB/)).toBeTruthy();
    expect(uploadMock).not.toHaveBeenCalled();
  });

  it("后端格式错误时原样展示可读原因", async () => {
    uploadMock.mockRejectedValue(
      new ApiError("DATASET_UPLOAD_INVALID", "CSV 必须包含 commit_hash 与 is_defect_introducing 两列"),
    );
    render(<CsvUploadCard />);
    await chooseCsv("bad.csv");
    // antd 会给两个汉字的按钮自动插入空格，可访问名是「上 传」
    await userEvent.click(screen.getByRole("button", { name: "上 传" }));

    expect(await screen.findByText(/必须包含 commit_hash/)).toBeTruthy();
  });
});
