// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { LoginPage, RegisterPage } from "./AuthPages";

afterEach(cleanup);

describe("LoginPage", () => {
  it("空表单不发请求，直接提示", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} onSwitchToRegister={() => {}} />);

    await userEvent.click(screen.getByRole("button", { name: "登录" }));

    expect(onLogin).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toContain("请输入用户名和密码");
  });

  it("提交正确的账号密码会调用登录回调", async () => {
    const onLogin = vi.fn().mockResolvedValue(undefined);
    render(<LoginPage onLogin={onLogin} onSwitchToRegister={() => {}} />);

    await userEvent.type(screen.getByLabelText("用户名"), "evaluator");
    await userEvent.type(screen.getByLabelText("密码"), "secret-123");
    await userEvent.click(screen.getByRole("button", { name: "登录" }));

    await waitFor(() =>
      expect(onLogin).toHaveBeenCalledWith({ username: "evaluator", password: "secret-123" }),
    );
  });

  it("登录失败时展示后端给出的提示", async () => {
    const onLogin = vi.fn().mockRejectedValue(new ApiError("INVALID_CREDENTIALS", "用户名或密码错误"));
    render(<LoginPage onLogin={onLogin} onSwitchToRegister={() => {}} />);

    await userEvent.type(screen.getByLabelText("用户名"), "evaluator");
    await userEvent.type(screen.getByLabelText("密码"), "wrong-pass");
    await userEvent.click(screen.getByRole("button", { name: "登录" }));

    expect((await screen.findByRole("alert")).textContent).toContain("用户名或密码错误");
  });

  it("可以切到注册页", async () => {
    const onSwitch = vi.fn();
    render(<LoginPage onLogin={vi.fn()} onSwitchToRegister={onSwitch} />);

    await userEvent.click(screen.getByRole("button", { name: "注册" }));

    expect(onSwitch).toHaveBeenCalledTimes(1);
  });
});

describe("RegisterPage", () => {
  it("密码短于下限时不提交，并提示长度要求", async () => {
    const onRegister = vi.fn();
    render(<RegisterPage onRegister={onRegister} onSwitchToLogin={() => {}} />);

    await userEvent.type(screen.getByLabelText("用户名"), "newbie");
    await userEvent.type(screen.getByLabelText("密码"), "123");
    await userEvent.click(screen.getByRole("button", { name: "注册并登录" }));

    expect(onRegister).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toContain("密码至少 8 位");
  });

  it("昵称留空时用用户名兜底", async () => {
    const onRegister = vi.fn().mockResolvedValue(undefined);
    render(<RegisterPage onRegister={onRegister} onSwitchToLogin={() => {}} />);

    await userEvent.type(screen.getByLabelText("用户名"), "newbie");
    await userEvent.type(screen.getByLabelText("密码"), "secret-123");
    await userEvent.click(screen.getByRole("button", { name: "注册并登录" }));

    await waitFor(() =>
      expect(onRegister).toHaveBeenCalledWith({
        username: "newbie",
        password: "secret-123",
        display_name: "newbie",
      }),
    );
  });

  it("用户名重复时展示后端提示", async () => {
    const onRegister = vi.fn().mockRejectedValue(new ApiError("USERNAME_TAKEN", "用户名已被占用"));
    render(<RegisterPage onRegister={onRegister} onSwitchToLogin={() => {}} />);

    await userEvent.type(screen.getByLabelText("用户名"), "taken");
    await userEvent.type(screen.getByLabelText("密码"), "secret-123");
    await userEvent.click(screen.getByRole("button", { name: "注册并登录" }));

    expect((await screen.findByRole("alert")).textContent).toContain("用户名已被占用");
  });
});
