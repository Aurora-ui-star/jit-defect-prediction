// 真实走查：用 Edge + CDP 打开被测系统，按场景操作/导航，采集页面实际文案、截图与接口响应体。
// 用法：node integration_test/tools/usability_scan.mjs
// 产出：integration_test/screenshots/usability_*.png
//       integration_test/screenshots/usability_scan.json（含每场景页面可见文案 + 接口调用 + 响应体摘要）
// 说明：本脚本只做「导航 + 读取页面实际呈现 + 按文本点击」，不做任何断言或结论；
//      结论由人工判读后写入 system_test/usability.docx。

import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import os from "node:os";

const REPO = path.resolve(import.meta.dirname, "..", "..");
const OUT_DIR = path.join(REPO, "integration_test", "screenshots");
const RESULT = path.join(OUT_DIR, "usability_scan.json");
const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:5173/";
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PORT = 9334;
const VIEWPORT = { width: 1600, height: 1000 };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function apiJson(p, options = {}) {
  const res = await fetch(API + p, options);
  const body = await res.json();
  if (!res.ok) throw new Error(`${p} ${res.status}`);
  return body;
}

async function session() {
  const stamp = `${Date.now()}`;
  const username = `usab_${stamp}`;
  const password = `Usab!${stamp}`;
  await apiJson("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  const login = await apiJson("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  return login.data.token;
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    this.listeners = [];
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
      } else if (msg.method) this.listeners.forEach((l) => l(msg));
    });
  }
  on(l) { this.listeners.push(l); }
  send(method, params = {}, sessionId) {
    const id = (this.id += 1);
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    this.ws.send(JSON.stringify(payload));
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }));
  }
}

function connect(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    ws.addEventListener("open", () => resolve(ws));
    ws.addEventListener("error", (e) => reject(new Error(`WS 失败 ${e.message ?? ""}`)));
  });
}

async function waitDevTools() {
  for (let i = 0; i < 60; i += 1) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/version`);
      if (res.ok) return (await res.json()).webSocketDebuggerUrl;
    } catch { /* 等待 */ }
    await sleep(500);
  }
  throw new Error("DevTools 未就绪");
}

// 场景：全部通过 URL 参数或页面内文本点击驱动，不伪造任何数据
const SCENARIOS = [
  {
    id: "US-S1", page: "风险提交", url: (ctx) => `?view=risks&repo=999999`,
    expectation: "仓库不存在时应给出明确提示，而不是空白列表或长时间加载",
  },
  {
    id: "US-S2", page: "提交详情", url: (ctx) => `?view=detail&repo=${ctx.repoId}&commit=deadbeefdeadbeefdeadbeef`,
    expectation: "提交不存在时应提示『提交不存在』并提供返回入口",
  },
  {
    id: "US-S3", page: "风险提交", url: (ctx) => `?view=risks&repo=${ctx.repoId}&level=HIGH`,
    expectation: "按等级筛选后页面文案与列表一致（筛选条件可见、可清除）",
  },
  {
    id: "US-S4", page: "风险提交", url: (ctx) => `?view=risks&repo=${ctx.repoId}`,
    pressText: "导出 CSV",
    expectation: "点击『导出 CSV』后给出版本/范围提示或直接下载，用户能确认操作成功",
  },
  {
    id: "US-S5", page: "模型训练", url: (ctx) => `?view=training&repo=${ctx.repoId}`,
    typeInto: { label: "训练集比例", value: "0.95" },
    pressText: "开始训练",
    expectation: "比例越界时在输入框附近就地标红说明允许范围，而不是只弹一条短暂提示",
  },
  {
    id: "US-S6", page: "数据集", url: (ctx) => `?view=datasets&repo=${ctx.repoId}`,
    expectation: "清洗前后对比是否给出差异说明（哪些行被排除、为什么）",
  },
  {
    id: "US-S7", page: "预测", url: (ctx) => `?view=predict&repo=${ctx.repoId}`,
    expectation: "模型来源（本仓库/全局）与特征集是否一眼可辨",
  },
  {
    id: "US-S8", page: "提交详情", url: (ctx) => `?view=detail&repo=${ctx.repoId}&commit=${ctx.commit}`,
    pressText: "LIME",
    expectation: "切换解释方法时有明确加载态，失败时给出可读原因",
  },
];

async function main() {
  await mkdir(OUT_DIR, { recursive: true });
  const token = await session();
  const repos = await apiJson("/repositories?page=1&size=50", { headers: { Authorization: `Bearer ${token}` } });
  const done = repos.data.items.find((r) => r.status === "DONE" && r.commits > 0);
  const preds = await apiJson(`/repositories/${done.id}/predictions?size=1`, { headers: { Authorization: `Bearer ${token}` } });
  const ctx = { repoId: done.id, commit: preds.data.items[0].commit_hash };

  const profile = path.join(os.tmpdir(), `edge-usab-${Date.now()}`);
  const edge = spawn(EDGE, [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
    `--window-size=${VIEWPORT.width},${VIEWPORT.height}`, "about:blank",
  ], { stdio: "ignore" });

  const ws = await connect(await waitDevTools());
  const cdp = new Cdp(ws);
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });

  let calls = [];
  cdp.on(async (msg) => {
    if (msg.sessionId !== sessionId) return;
    if (msg.method === "Network.requestWillBeSent") {
      calls.push({ requestId: msg.params.requestId, method: msg.params.request.method, url: msg.params.request.url, status: null, body: null });
    }
    if (msg.method === "Network.responseReceived") {
      const entry = calls.find((c) => c.requestId === msg.params.requestId);
      if (!entry) return;
      entry.status = msg.params.response.status;
      entry.mimeType = msg.params.response.mimeType;
      if (entry.url.includes("/api/v1/")) {
        try {
          const body = await cdp.send("Network.getResponseBody", { requestId: entry.requestId }, sessionId);
          entry.body = (body.body || "").slice(0, 1200);
        } catch { /* 无 body（如 304/重定向）时忽略 */ }
      }
    }
  });

  await cdp.send("Page.enable", {}, sessionId);
  await cdp.send("Network.enable", {}, sessionId);
  await cdp.send("Runtime.enable", {}, sessionId);
  await cdp.send("Emulation.setDeviceMetricsOverride", { ...VIEWPORT, deviceScaleFactor: 1, mobile: false }, sessionId);
  await cdp.send("Page.addScriptToEvaluateOnNewDocument",
    { source: `window.localStorage.setItem('jit-token', ${JSON.stringify(token)});` }, sessionId);

  const results = [];
  for (const sc of SCENARIOS) {
    calls = [];
    const url = APP + sc.url(ctx);
    await cdp.send("Page.navigate", { url }, sessionId);
    await sleep(6500);

    if (sc.typeInto) {
      // 按标签文本就近找输入框并写入（Ant Design InputNumber）
      const script = `(() => {
        const label = ${JSON.stringify(sc.typeInto.label)};
        const nodes = [...document.querySelectorAll('label, span, div')].filter(n => n.textContent && n.textContent.trim().startsWith(label));
        const host = nodes[0];
        if (!host) return 'label-not-found';
        const box = host.closest('div')?.parentElement?.querySelector('input');
        if (!box) return 'input-not-found';
        box.focus();
        const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
        setter.call(box, ${JSON.stringify(sc.typeInto.value)});
        box.dispatchEvent(new Event('input', { bubbles: true }));
        box.dispatchEvent(new Event('change', { bubbles: true }));
        box.blur();
        return 'ok';
      })()`;
      const typed = await cdp.send("Runtime.evaluate", { expression: script, returnByValue: true }, sessionId);
      results.push({ id: sc.id, step: "typeInto", result: typed.result.value });
      await sleep(600);
    }

    if (sc.pressText) {
      const script = `(() => {
        const target = ${JSON.stringify(sc.pressText)};
        const nodes = [...document.querySelectorAll('button, a, span, div')]
          .filter(n => n.textContent && n.textContent.trim() === target);
        if (!nodes.length) return 'text-not-found';
        nodes[nodes.length - 1].click();
        return 'clicked';
      })()`;
      const clicked = await cdp.send("Runtime.evaluate", { expression: script, returnByValue: true }, sessionId);
      results.push({ id: sc.id, step: "press", result: clicked.result.value });
      await sleep(2600);
    }

    const text = await cdp.send("Runtime.evaluate", {
      expression: "document.body.innerText.replace(/\\n{2,}/g,'\\n').slice(0, 2500)", returnByValue: true,
    }, sessionId);
    const shot = await cdp.send("Page.captureScreenshot", { format: "png" }, sessionId);
    const file = path.join(OUT_DIR, `usability_${sc.id.replace("US-", "").toLowerCase()}_${sc.page}.png`);
    await writeFile(file, Buffer.from(shot.data, "base64"));

    const apiCalls = calls
      .filter((c) => c.url.includes("/api/v1/"))
      .map((c) => ({ method: c.method, url: c.url.slice(0, 160), status: c.status, bodyHead: c.body ? c.body.slice(0, 400) : null }));

    results.push({
      id: sc.id, page: sc.page, url, expectation: sc.expectation,
      screenshot: path.basename(file), visibleText: text.result.value, apiCalls,
    });
    console.log(`${sc.id} ${sc.page} -> ${path.basename(file)} (API ${apiCalls.length})`);
  }

  await writeFile(RESULT, JSON.stringify({ scannedAt: new Date().toISOString(), context: ctx, results }, null, 2), "utf8");
  console.log("RESULT", RESULT);
  ws.close();
  edge.kill();
  await sleep(400);
}

main().catch((e) => { console.error("走查失败:", e.message); process.exit(1); });
