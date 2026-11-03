import { useState } from "react";

import { asApiError } from "../api/client";

/** 登录 / 注册两个页面共用的外壳：品牌、标题、说明与切换入口。 */
interface AuthShellProps {
  title: string;
  description: string;
  children: React.ReactNode;
  altText: string;
  altAction: string;
  onAlt: () => void;
}

function AuthShell({ title, description, children, altText, altAction, onAlt }: AuthShellProps) {
  return (
    <div className="auth-screen">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="auth-brand-mark">JIT</span>
          <span className="auth-brand-copy">
            <strong>即时软件缺陷预测</strong>
            <span>Quality Intelligence</span>
          </span>
        </div>
        <h1 className="auth-title">{title}</h1>
        <p className="auth-desc">{description}</p>
        {children}
        <p className="auth-alt">
          {altText}
          <button type="button" onClick={onAlt}>
            {altAction}
          </button>
        </p>
      </div>
    </div>
  );
}

interface LoginPageProps {
  onLogin: (payload: { username: string; password: string }) => Promise<void>;
  onSwitchToRegister: () => void;
}

/**
 * 登录页。
 *
 * 校验放在提交时而不是输入时：用户边打字边看红字很吵，而登录只有一次提交动作。
 */
export function LoginPage({ onLogin, onSwitchToRegister }: LoginPageProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("请输入用户名和密码");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await onLogin({ username: username.trim(), password });
    } catch (cause) {
      setError(asApiError(cause).message || "登录失败，请检查用户名与密码");
    } finally {
      setPending(false);
    }
  };

  return (
    <AuthShell
      title="登录"
      description="使用账号进入控制台，继续审查高风险提交。"
      altText="还没有账号？"
      altAction="注册"
      onAlt={onSwitchToRegister}
    >
      <form className="auth-form" onSubmit={submit} aria-label="登录表单">
        <label className="auth-field">
          <span className="auth-field-label">用户名</span>
          <input
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label className="auth-field">
          <span className="auth-field-label">密码</span>
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error && (
          <p className="auth-error" role="alert">
            {error}
          </p>
        )}
        <button className="auth-submit" type="submit" disabled={pending}>
          {pending ? "登录中…" : "登录"}
        </button>
      </form>
    </AuthShell>
  );
}

interface RegisterPageProps {
  onRegister: (payload: {
    username: string;
    password: string;
    display_name: string;
  }) => Promise<void>;
  onSwitchToLogin: () => void;
  /** 密码最小长度，与后端保持一致 */
  minPasswordLength?: number;
}

/** 注册页；注册成功直接进入控制台，不再要求二次登录。 */
export function RegisterPage({
  onRegister,
  onSwitchToLogin,
  minPasswordLength = 8,
}: RegisterPageProps) {
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!username.trim()) {
      setError("请输入用户名");
      return;
    }
    if (password.length < minPasswordLength) {
      setError(`密码至少 ${minPasswordLength} 位`);
      return;
    }
    setPending(true);
    setError(null);
    try {
      await onRegister({
        username: username.trim(),
        password,
        display_name: displayName.trim() || username.trim(),
      });
    } catch (cause) {
      setError(asApiError(cause).message || "注册失败，请换一个用户名试试");
    } finally {
      setPending(false);
    }
  };

  return (
    <AuthShell
      title="注册"
      description="创建账号后即可保存你的偏好设置，关掉重开也能恢复。"
      altText="已经有账号了？"
      altAction="登录"
      onAlt={onSwitchToLogin}
    >
      <form className="auth-form" onSubmit={submit} aria-label="注册表单">
        <label className="auth-field">
          <span className="auth-field-label">用户名</span>
          <input
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label className="auth-field">
          <span className="auth-field-label">昵称（可选）</span>
          <input
            name="display_name"
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
          />
        </label>
        <label className="auth-field">
          <span className="auth-field-label">密码</span>
          <input
            name="password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <p className="auth-hint">密码至少 {minPasswordLength} 位</p>
        {error && (
          <p className="auth-error" role="alert">
            {error}
          </p>
        )}
        <button className="auth-submit" type="submit" disabled={pending}>
          {pending ? "注册中…" : "注册并登录"}
        </button>
      </form>
    </AuthShell>
  );
}
