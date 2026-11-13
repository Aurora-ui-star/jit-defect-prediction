import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";
import { Button, Result, Typography } from "antd";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/**
 * 顶层错误边界。
 *
 * React 17 之后，渲染期抛出的异常不再冒泡到 window，而是整棵树被卸载——
 * 表现为「白屏 + 控制台一堆红字」，用户只能刷新且不知道发生了什么。
 * 这里兜住渲染异常，给出可行动的错误面板（重新加载 / 复制堆栈），
 * 让「某个页面写崩了」不至于连累整个控制台。
 *
 * 注意：它只捕获渲染、生命周期与构造函数里的异常；
 * 事件回调与异步 Promise 里的错误仍需各自 try/catch。
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // 保留一份完整栈：用户反馈截图往往只有面板，控制台才有定位信息
    console.error("页面渲染异常：", error, info.componentStack);
  }

  private handleReload = (): void => {
    window.location.reload();
  };

  render(): ReactNode {
    const { error } = this.state;
    if (error === null) return this.props.children;

    return (
      <Result
        status="error"
        title="页面出错了"
        subTitle="当前页面渲染时发生异常，已阻止整页白屏。可以重新加载，或复制错误信息反馈给开发者。"
        extra={
          <Button type="primary" onClick={this.handleReload}>
            重新加载
          </Button>
        }
      >
        <Typography.Paragraph
          code
          copyable={{ text: error.stack ?? error.message, tooltips: ["复制堆栈", "已复制"] }}
        >
          {error.message}
        </Typography.Paragraph>
      </Result>
    );
  }
}
