/**
 * 登录态与用户设置的接口封装。
 *
 * 令牌存 localStorage：本项目是同源 SPA（Vite 代理到后端），没有跨站场景，
 * localStorage 足够且实现简单。已知局限是对 XSS 无防护，未采用 httpOnly Cookie
 * 是因为要额外处理 CSRF 与代理下的 cookie 域，成本与收益不匹配——
 * 该局限已在 `add-auth-and-console-shell` 的 design.md 与测试报告中写明。
 */

import { apiGet, apiPost, apiPut } from "./client";

/**
 * 登录开关：默认关闭，后端 `/auth/*` 合并后再打开，避免前端被自己的守卫锁死。
 *
 * 写成函数而不是模块级常量：常量在模块加载时求值，测试里 `vi.stubEnv` 就改不动它，
 * 「开关关闭时行为不变」这条验收场景会变得没法测。
 */
export function isAuthEnabled(): boolean {
  // 未配置时默认**启用**。
  //
  // 语义变更（B1 落地后）：后端已给全部业务路由挂上登录依赖，
  // 此时「前端不启用登录」不再是「跳过校验」，而是「每个请求都 401、全站空白」。
  // 而 .env 被 .gitignore 忽略、仓库里只有 .env.example —— 新克隆的人根本不会有
  // .env，VITE_AUTH_ENABLED 为 undefined。若仍按 `=== "true"` 判断，
  // 每个人默认都进不去。所以改为「只有显式写 false 才关闭」。
  return import.meta.env.VITE_AUTH_ENABLED !== "false";
}

const TOKEN_KEY = "jit-token";

/** 广播「需要重新登录」，由 App 统一订阅并跳登录页，避免各页面各写一遍。 */
export const UNAUTHORIZED_EVENT = "jit:unauthorized";

export interface AuthUser {
  username: string;
  display_name: string;
}

export interface AuthSession {
  token: string;
  user: AuthUser;
}

/** 读取本地令牌；无令牌或环境不支持 localStorage 时返回 null。 */
export function readToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

/** 写入令牌。 */
export function saveToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, token);
}

/** 清除令牌（退出登录、或收到 401 时调用）。 */
export function clearToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
}

/** 通知全局：令牌失效，需要回到登录页。 */
export function broadcastUnauthorized(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
}

/** 注册：成功后直接拿到令牌，无需二次登录。 */
export async function register(payload: {
  username: string;
  password: string;
  display_name: string;
}): Promise<AuthSession> {
  return apiPost<AuthSession>("/auth/register", payload);
}

/** 登录：用户名 + 密码。 */
export async function login(payload: {
  username: string;
  password: string;
}): Promise<AuthSession> {
  return apiPost<AuthSession>("/auth/login", payload);
}

/** 查询当前登录用户；未登录时后端返回 UNAUTHORIZED。 */
export async function fetchMe(): Promise<AuthUser> {
  return apiGet<AuthUser>("/auth/me");
}

/** 用户设置：键值对。未保存过的键不出现在结果里，由调用方回落默认值。 */
export type UserSettings = Record<string, string>;

/** 读取全部已保存的设置。 */
export async function fetchSettings(): Promise<UserSettings> {
  return apiGet<UserSettings>("/me/settings");
}

/** 合并式保存：只提交的键会被更新，未提交的键保持不变。 */
export async function saveSettings(patch: UserSettings): Promise<UserSettings> {
  return apiPut<UserSettings>("/me/settings", patch);
}
