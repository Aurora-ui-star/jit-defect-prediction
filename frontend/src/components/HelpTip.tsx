import { Popover } from "antd";
import type { ReactNode } from "react";

interface HelpTipProps {
  /** 弹层标题，一句话点明这个指标是什么。 */
  title?: string;
  /** 解释内容。支持多段，避免在界面上塞小字。 */
  children: ReactNode;
  /** 无障碍名称；默认取 title。 */
  label?: string;
  /**
   * 弹层展开方向；默认向上。
   *
   * 默认 `top` 而不是 `right`：问号在标签行，`right` 的弹层垂直居中于问号，
   * 会向下盖住标签正下方的输入框——用户想点输入框时点到的是弹层。
   * 向上展开则不会遮挡任何控件。
   */
  placement?: "right" | "top" | "bottom" | "left" | "topLeft" | "topRight";
}

/**
 * 小问号解释。
 *
 * 为什么用它替代页面上的说明小字：说明文字一多，界面就变成「说明书」，
 * 用户既不会读、又占掉本该给数据的位置。问号的好处是**默认不占地方，
 * 需要时才展开**，而且能放多段、列表、例子，比一行灰色小字解释得清楚。
 *
 * 交互细节（三处都踩过坑，别再改回去）：
 *
 * 1. **不用 `click` 触发**。`click` 打开后弹层会常驻，鼠标移到输入框上方时
 *    正好落在弹层上，点下去命中的是弹层而不是输入框。
 *    改用 `hover` + `focus`：鼠标移开即收，触屏/键盘靠聚焦打开。
 * 2. **阻止 click 冒泡**。按钮常常被放在 `<label>` 里，浏览器会把 label 内的
 *    点击转发给被标注的控件（antd Select 的 input），于是「点问号」会顺带
 *    打开下拉框，看起来像「点不到框里」。
 * 3. **间距留给弹层**。`mouseLeaveDelay` 略大于 0，避免鼠标在问号与弹层之间
 *    的 1~2px 缝隙上抖动导致闪开闪合。
 */
export function HelpTip({ title, children, label, placement = "top" }: HelpTipProps) {
  return (
    <Popover
      trigger={["hover", "focus"]}
      placement={placement}
      mouseLeaveDelay={0.08}
      title={title}
      content={<div className="help-tip-body">{children}</div>}
      overlayClassName="help-tip-overlay"
    >
      <button
        type="button"
        className="help-tip"
        aria-label={label ?? (title ? `说明：${title}` : "说明")}
        onClick={(event) => {
          // 不让点击冒泡到外层 <label>：否则浏览器会把这次点击转发给
          // label 关联的 Select / Input，问号与输入框同时响应。
          event.stopPropagation();
        }}
        onKeyDown={(event) => {
          // 回车/空格在 button 上会触发 click，同样要挡住 label 的转发
          if (event.key === "Enter" || event.key === " ") {
            event.stopPropagation();
          }
        }}
      >
        ?
      </button>
    </Popover>
  );
}

interface LabelWithTipProps {
  /** 界面上的标签文字。 */
  label: ReactNode;
  title?: string;
  /** 解释内容。 */
  children: ReactNode;
  /** 覆盖默认的展开方向；表单字段一律保持向上。 */
  placement?: HelpTipProps["placement"];
}

/**
 * 「标签 + 问号」的组合。
 *
 * 表单字段、表格列头、统计卡片都重复这个形状，抽出来保证问号的位置、
 * 尺寸与点击热区一致，不出现「有的在文字后、有的在下一行」。
 */
export function LabelWithTip({ label, title, children, placement }: LabelWithTipProps) {
  return (
    <span className="label-with-tip">
      <span>{label}</span>
      <HelpTip title={title} placement={placement}>
        {children}
      </HelpTip>
    </span>
  );
}
