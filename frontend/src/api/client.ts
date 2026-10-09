/** 后端接口客户端：统一处理响应信封与错误。 */

export interface Envelope<T> {
  code: number | string;
  message: string;
  data: T | null;
  traceId: string;
}

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

/** 发起 GET 请求并解开统一响应信封；失败时抛出带后端 message 的错误。 */
export async function apiGet<T>(path: string): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`);
  const body = (await resp.json()) as Envelope<T>;
  if (!resp.ok || body.code !== 0) {
    throw new Error(body.message || `HTTP ${resp.status}`);
  }
  return body.data as T;
}
