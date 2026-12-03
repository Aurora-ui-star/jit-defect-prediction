// @vitest-environment jsdom
import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { HelpTip, LabelWithTip } from "./HelpTip";

afterEach(() => {
  cleanup();
});

describe("HelpTip", () => {
  it("点击问号不会把点击冒泡给外层（否则 label 会转发给输入框）", async () => {
    const onOuterClick = vi.fn();
    render(
      // 用 div 模拟包住字段的 label：浏览器会把 label 内的点击转发给被标注的控件
      <div onClick={onOuterClick}>
        <HelpTip title="示例">解释内容</HelpTip>
      </div>,
    );

    await userEvent.click(screen.getByRole("button", { name: "说明：示例" }));

    // 冒泡被挡住：外层收不到这次点击，输入框就不会被顺带激活
    expect(onOuterClick).not.toHaveBeenCalled();
  });

  it("回车触发的点击同样不向外冒泡", async () => {
    const onOuterClick = vi.fn();
    render(
      <div onClick={onOuterClick}>
        <HelpTip title="示例">解释内容</HelpTip>
      </div>,
    );

    const help = screen.getByRole("button", { name: "说明：示例" });
    help.focus();
    await userEvent.keyboard("{Enter}");

    expect(onOuterClick).not.toHaveBeenCalled();
  });

  it("聚焦即可展开解释，供键盘用户使用", async () => {
    render(
      <HelpTip title="这个指标怎么算">
        <p>分母是已标注样本，不是样本总数。</p>
      </HelpTip>,
    );

    await userEvent.tab();
    expect(await screen.findByText(/分母是已标注样本/)).toBeTruthy();
  });

  it("LabelWithTip 把标签和问号排在一起，问号可独立聚焦", () => {
    render(
      <LabelWithTip label="训练集比例" title="比例决定什么">
        <p>前 80% 训练，后 20% 检验。</p>
      </LabelWithTip>,
    );

    expect(screen.getByText("训练集比例")).toBeTruthy();
    const help = screen.getByRole("button", { name: "说明：比例决定什么" });
    // 可聚焦：说明它有独立的交互热区，不是装饰性图标
    expect(help.tagName).toBe("BUTTON");
  });
});
