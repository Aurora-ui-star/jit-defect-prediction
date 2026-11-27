/**
 * 极简 CSV 解析（仅用于上传前的本地预览）。
 *
 * 为什么要在前端解析一遍：用户上传的是一份几百 MB 的 Kamei 原始表，
 * 传完之后只能看到「有效 N 条」这样的汇总数字，**看不到自己到底传了什么**。
 * 列名有没有对、标签列是不是被当成了一列普通特征、时间格式对不对，
 * 都得亲眼看见才能确认。这里只取前若干行做展示，不参与入库判定。
 *
 * 支持的处理：
 * - 引号包裹的字段（含逗号与换行）`"a,b"`；
 * - 双引号转义 `""`；
 * - CRLF / LF 两种换行；
 * - UTF-8 BOM 剥离。
 *
 * 不支持：类型推断、注释行、分隔符自动识别（固定逗号）。
 * 预览只需要「看起来对」，不需要「算得准」——真正的校验由后端做。
 */
export interface CsvPreview {
  headers: string[];
  rows: string[][];
  /** 文件实际总行数（不含表头）；只统计到上限为止，避免卡死 */
  scannedRows: number;
  /** 是否因为超过行数上限而截断 */
  truncated: boolean;
}

/** 预览最多解析多少行：足够看清列结构与数据形态，又不至于卡住浏览器。 */
export const PREVIEW_MAX_ROWS = 50;
/** 预览最多解析多少字符：超大文件不整份读进内存。 */
const PREVIEW_MAX_CHARS = 2_000_000;

/** 把整段 CSV 文本切成二维数组（含表头）。 */
function splitCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;

  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];

    if (quoted) {
      if (char === '"') {
        if (text[index + 1] === '"') {
          field += '"';
          index += 1;
        } else {
          quoted = false;
        }
      } else {
        field += char;
      }
      continue;
    }

    if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else if (char === "\r") {
      // CRLF 的 \r 直接丢弃，换行交给 \n 处理
    } else {
      field += char;
    }
  }

  // 文件末尾没有换行时补最后一行
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }

  return rows.filter((item) => item.some((cell) => cell.trim() !== ""));
}

/** 解析 CSV 文本，返回预览用的表头与前若干行。 */
export function buildCsvPreview(text: string, limit = PREVIEW_MAX_ROWS): CsvPreview {
  const source = text.replace(/^\ufeff/, "");
  const clipped = source.length > PREVIEW_MAX_CHARS ? source.slice(0, PREVIEW_MAX_CHARS) : source;
  const all = splitCsv(clipped);
  if (all.length === 0) {
    return { headers: [], rows: [], scannedRows: 0, truncated: false };
  }
  const [headers, ...body] = all;
  return {
    headers: headers.map((item) => item.trim()),
    rows: body.slice(0, limit),
    scannedRows: body.length,
    truncated: body.length > limit || clipped.length < source.length,
  };
}

/** 读取本地文件并按 UTF-8 解析出预览；解码失败时抛出可读错误。 */
export async function previewLocalCsv(file: File, limit = PREVIEW_MAX_ROWS): Promise<CsvPreview> {
  // 只读前 PREVIEW_MAX_CHARS 个字节：File 的 slice 不会把整个文件读进内存
  const blob = file.slice(0, PREVIEW_MAX_CHARS);
  const buffer = await blob.arrayBuffer();
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: false }).decode(buffer);
  } catch {
    throw new Error("这个文件不是 UTF-8 文本，无法预览。请另存为 UTF-8 编码的 CSV。");
  }
  return buildCsvPreview(text, limit);
}
