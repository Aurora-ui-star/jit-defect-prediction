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
