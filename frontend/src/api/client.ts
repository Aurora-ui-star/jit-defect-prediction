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
  const resp = await fetch(`${BASE_URL}${path}`);
  return unwrap(resp, await readEnvelope<T>(resp));
}

/** 发起 JSON 格式的 POST 请求；信封与错误处理同 {@link apiGet}。 */
export async function apiPost<T>(path: string, payload: unknown): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return unwrap(resp, await readEnvelope<T>(resp));
}

/**
 * 发起 DELETE 请求；信封与错误处理同 {@link apiGet}。
 *
 * 不传 body：后端的删除接口只按路径里的标识定位资源，语义上也不该有请求体。
 */
export async function apiDelete<T>(path: string): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, { method: "DELETE" });
  return unwrap(resp, await readEnvelope<T>(resp));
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
  const resp = await fetch(`${BASE_URL}${path}`);
  const contentType = resp.headers.get("content-type") ?? "";

  if (!resp.ok || contentType.includes("application/json")) {
    const body = await readEnvelope<unknown>(resp);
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
