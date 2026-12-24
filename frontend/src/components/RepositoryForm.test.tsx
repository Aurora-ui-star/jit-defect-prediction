// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RepositoryForm } from "./RepositoryForm";

afterEach(cleanup);

describe("RepositoryForm", () => {
  it("渲染地址与提交数上限两个输入框", () => {
    render(<RepositoryForm submitting={false} onSubmit={() => {}} />);
    expect(screen.getByLabelText("仓库地址")).toBeTruthy();
    expect(screen.getByLabelText("提交数上限")).toBeTruthy();
  });

  it("提交时把输入值原样回调给父组件", async () => {
    const onSubmit = vi.fn();
    render(<RepositoryForm submitting={false} onSubmit={onSubmit} />);

    fireEvent.change(screen.getByLabelText("仓库地址"), {
      target: { value: "https://github.com/a/b" },
    });
    fireEvent.change(screen.getByLabelText("提交数上限"), { target: { value: "500" } });
    fireEvent.click(screen.getByText("开始分析"));

    // antd Form 的 onFinish 在异步校验后触发，需等待
    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith({
        url: "https://github.com/a/b",
        maxCommits: "500",
        // 没动特征集时默认 Kamei 14 维，与后端回填的默认值一致
        featureSets: ["kamei14"],
        // 默认不跳过 SZZ 缺陷标注
        skipLabeling: false,
      }),
    );
  });

  it("打开跳过标注开关后提交 skipLabeling=true", async () => {
    const onSubmit = vi.fn();
    render(<RepositoryForm submitting={false} onSubmit={onSubmit} />);

    fireEvent.change(screen.getByLabelText("仓库地址"), {
      target: { value: "https://github.com/a/b" },
    });
    fireEvent.click(screen.getByRole("switch", { name: "跳过缺陷标注" }));
    fireEvent.click(screen.getByText("开始分析"));

    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith({
        url: "https://github.com/a/b",
        maxCommits: "",
        featureSets: ["kamei14"],
        skipLabeling: true,
      }),
    );
  });

  it("提交中禁用按钮并改文案，避免重复提交", () => {
    render(<RepositoryForm submitting onSubmit={() => {}} />);
    // antd Button 把文案放在内层 span，禁用属性在外层 button 上
    const button = screen.getByText("提交中…").closest("button");
    expect(button?.hasAttribute("disabled")).toBe(true);
  });

  it("展示字段级错误", () => {
    render(
      <RepositoryForm
        submitting={false}
        onSubmit={() => {}}
        serverErrors={{ url: "仓库地址格式非法" }}
      />,
    );
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toBe("仓库地址格式非法");
  });

  it("同时展示两个字段的错误", () => {
    render(
      <RepositoryForm
        submitting={false}
        onSubmit={() => {}}
        serverErrors={{ url: "地址错", max_commits: "上限错" }}
      />,
    );
    expect(screen.getAllByRole("alert")).toHaveLength(2);
  });

  it("展示整体错误提示", () => {
    render(
      <RepositoryForm submitting={false} onSubmit={() => {}} errorMessage="网络连接失败" />,
    );
    expect(screen.getByText("网络连接失败")).toBeTruthy();
  });

});
