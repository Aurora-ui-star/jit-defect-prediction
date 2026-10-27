/**
 * 触发浏览器下载已获取的 Blob。
 *
 * 抽成独立函数而不是内联在页面里，是为了可测：jsdom 里 URL.createObjectURL
 * 与 a.click() 都不存在，页面组件只要断言「调用了下载」即可，具体机制在此验证。
 */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  // 必须挂到文档里才能触发下载（Firefox 与部分 Chromium 版本要求）
  document.body.appendChild(link);
  link.click();
  link.remove();
  // 立刻回收：不释放会一直占着内存直到页面卸载
  URL.revokeObjectURL(url);
}

/**
 * 把文件名里的非法字符替换掉，避免浏览器拒绝保存。
 *
 * 后端已生成安全文件名，这里是兜底：URL 末段可能含空格或中文。
 */
export function sanitizeFilename(name: string, fallback = "download.csv"): string {
  const cleaned = name.replace(/[\\/:*?"<>|\r\n]/g, "_").trim();
  return cleaned || fallback;
}
