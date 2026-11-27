/** 后端接口客户端：统一处理响应信封与错误。 */

export interface Envelope<T> {
  code: number | string;
  message: string;
  data: T | null;
  traceId: string;
}

/**
 * 携带后端错误码的接口错误。
 *
 * 页面需要按错误码区分处理（如 PREDICTION_NOT_READY 要给出「分析未完成」提示、
 * 而不是当成通用错误），因此错误对象必须保留 code。
 */
export class ApiError extends Error {
  readonly code: number | string;
  readonly traceId: string;

  constructor(code: number | string, message: string, traceId = "") {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.traceId = traceId;
  }
}

/** 把任意抛出物归一成 ApiError；非 ApiError 的（如网络错误）错误码置空。 */
export function asApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  const message = error instanceof Error ? error.message : String(error);
  return new ApiError("", message);
}

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

/** 后端表示「未登录 / 令牌失效」的错误码；HTTP 401 也按它处理。 */
const UNAUTHORIZED_CODE = "UNAUTHORIZED";

/**
 * 构造请求头：有令牌就带上 `Authorization`，否则原样返回。
 *
 * 令牌直接从 localStorage 读、不引入模块级缓存——退出登录与清理令牌发生在
 * 其它模块里，缓存会导致「已退出但仍带着旧令牌发请求」。
 */
function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = { ...extra };
  const token =
    typeof window === "undefined" ? null : window.localStorage.getItem("jit-token");
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

/**
 * 401 时清掉本地令牌并广播，交由 App 跳登录页。
 *
 * 这里只做「清理与广播」，不做跳转——客户端层不该知道路由长什么样。
 */
function handleUnauthorized(resp: Response, body: Envelope<unknown>): void {
  const isAuthFailure = resp.status === 401 || String(body.code) === UNAUTHORIZED_CODE;
  if (!isAuthFailure) return;
  if (typeof window === "undefined") return;
  window.localStorage.removeItem("jit-token");
  window.dispatchEvent(new Event("jit:unauthorized"));
}

/** 把响应体解析为统一信封；空响应体或非 JSON 时按状态码回退，不抛解析异常。 */
async function readEnvelope<T>(resp: Response): Promise<Envelope<T>> {
  try {
    return (await resp.json()) as Envelope<T>;
  } catch {
    return { code: resp.ok ? 0 : resp.status, message: "", data: null, traceId: "" };
  }
}

/** 按信封约定判定失败并抛出带错误码的 ApiError。 */
function unwrap<T>(resp: Response, body: Envelope<T>): T {
  if (!resp.ok || body.code !== 0) {
    throw new ApiError(body.code, body.message || `HTTP ${resp.status}`, body.traceId);
  }
  return body.data as T;
}

/** 发起 GET 请求并解开统一响应信封；失败时抛出带后端错误码的 ApiError。 */
export async function apiGet<T>(path: string): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, { headers: authHeaders() });
  const body = await readEnvelope<T>(resp);
  handleUnauthorized(resp, body);
  return unwrap(resp, body);
}

/** 发起 JSON 格式的 POST 请求；信封与错误处理同 {@link apiGet}。 */
export async function apiPost<T>(path: string, payload: unknown): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  const body = await readEnvelope<T>(resp);
  handleUnauthorized(resp, body);
  return unwrap(resp, body);
}

/** 发起 JSON 格式的 PUT 请求；信封与错误处理同 {@link apiGet}。 */
export async function apiPut<T>(path: string, payload: unknown): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, {
    method: "PUT",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  const body = await readEnvelope<T>(resp);
  handleUnauthorized(resp, body);
  return unwrap(resp, body);
}

/** 发起 DELETE 请求；信封与错误处理同 {@link apiGet}。 */
export async function apiDelete<T>(path: string): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  const body = await readEnvelope<T>(resp);
  handleUnauthorized(resp, body);
  return unwrap(resp, body);
}

/**
 * 上传原始请求体（CSV 等非 JSON 内容）。
 *
 * 文件流不能经过 `JSON.stringify`，因此单独提供入口；错误仍按统一信封解析。
 */
export async function apiUpload<T>(
  path: string,
  body: BodyInit,
  contentType: string | null = "text/csv; charset=utf-8",
): Promise<T> {
  // `contentType` 传 null 时不写该头，交给浏览器自己补：
  // multipart/form-data 的 boundary 由浏览器生成，手写会把 boundary 丢掉，后端解析失败。
  const resp = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: contentType === null ? authHeaders() : authHeaders({ "Content-Type": contentType }),
    body,
  });
  const envelope = await readEnvelope<T>(resp);
  handleUnauthorized(resp, envelope);
  return unwrap(resp, envelope);
}

/** 一次文件下载的结果。 */
export interface DownloadResult {
  blob: Blob;
  /** 后端在 Content-Disposition 里给出的文件名；缺失时由调用方兜底命名 */
  filename: string;
  /** 后端放在响应头里的条数（如 X-Risk-Count），无此头时为 null */
  rowCount: number | null;
}

/** 从 Content-Disposition 里取文件名，支持 filename 与 RFC 5987 的 filename*。 */
function parseFilename(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8?.[1]) return decodeURIComponent(utf8[1]);
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain?.[1] ?? fallback;
}

/** 读取响应头里的整数计数，缺失或非数字时返回 null。 */
function parseCount(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

/**
 * 下载一个文件（CSV 等）。
 *
 * 成功时后端返回文件流、**不套 JSON 信封**；失败时仍返回 JSON 信封。
 * 因此不能复用 `readEnvelope`——先看 content-type，再决定按文件还是按错误处理。
 * 错误码（如 PREDICTION_NOT_READY）必须原样抛出，页面要据此给不同提示。
 */
export async function apiDownload(
  path: string,
  options: { fallbackFilename: string; countHeader?: string } = { fallbackFilename: "download.csv" },
): Promise<DownloadResult> {
  const resp = await fetch(`${BASE_URL}${path}`, { headers: authHeaders() });
  const contentType = resp.headers.get("content-type") ?? "";

  if (!resp.ok || contentType.includes("application/json")) {
    const body = await readEnvelope<unknown>(resp);
    handleUnauthorized(resp, body);
    throw new ApiError(
      body.code,
      body.message || `HTTP ${resp.status}`,
      body.traceId,
    );
  }

  return {
    blob: await resp.blob(),
    filename: parseFilename(resp.headers.get("content-disposition"), options.fallbackFilename),
    rowCount: options.countHeader ? parseCount(resp.headers.get(options.countHeader.toLowerCase())) : null,
  };
}
