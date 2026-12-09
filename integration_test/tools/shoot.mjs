// 用 Edge + CDP 采集前端页面截图（联调证据）。
// 用法：node integration_test/tools/shoot.mjs
// 依赖：Node 22+（内置 WebSocket）、本机 Edge；后端 8000 与前端 5173 需已启动。

import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import os from "node:os";

const REPO = path.resolve(import.meta.dirname, "..", "..");
const OUT_DIR = path.join(REPO, "integration_test", "screenshots");
const EVIDENCE = path.join(REPO, "integration_test", "screenshots", "network_evidence.json");
const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:5173/";
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PORT = 9333;
const VIEWPORT = { width: 1600, height: 1000 };

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function apiJson(pathname, options = {}) {
  const response = await fetch(API + pathname, options);
  const body = await response.json();
  if (!response.ok) throw new Error(`${pathname} -> ${response.status} ${JSON.stringify(body).slice(0, 200)}`);
  return body;
}

async function createSession() {
  const stamp = `${Date.now()}`;
  const username = `shot_${stamp}`;
  const password = `Shot!${stamp}`;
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

async function collectContext(token) {
  const headers = { Authorization: `Bearer ${token}` };
  const repos = await apiJson("/repositories?page=1&size=50", { headers });
  const done = repos.data.items.find((r) => r.status === "DONE" && r.commits > 0) ?? repos.data.items[0];
  const predictions = await apiJson(`/repositories/${done.id}/predictions?size=1`, { headers });
  return {
    repoId: done.id,
    commit: predictions.data.items[0].commit_hash,
  };
}

function launchEdge(profileDir) {
  const args = [
    "--headless=new",
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${profileDir}`,
    "--disable-gpu",
    "--hide-scrollbars",
    "--no-first-run",
    "--no-default-browser-check",
    `--window-size=${VIEWPORT.width},${VIEWPORT.height}`,
    "about:blank",
  ];
  const child = spawn(EDGE, args, { stdio: "ignore", detached: false });
  return child;
}

async function waitForDevTools() {
  for (let i = 0; i < 60; i += 1) {
    try {
      const response = await fetch(`http://127.0.0.1:${PORT}/json/version`);
      if (response.ok) return (await response.json()).webSocketDebuggerUrl;
    } catch {
      /* 还没起来 */
    }
    await sleep(500);
  }
  throw new Error("Edge DevTools 未就绪");
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    this.listeners = [];
    ws.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this.pending.has(message.id)) {
        const { resolve, reject } = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(message.error.message));
        else resolve(message.result);
      } else if (message.method) {
        for (const listener of this.listeners) listener(message);
      }
    });
  }

  on(listener) {
    this.listeners.push(listener);
  }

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
    ws.addEventListener("error", (event) => reject(new Error(`WS 连接失败: ${event.message ?? ""}`)));
  });
}

async function main() {
  await mkdir(OUT_DIR, { recursive: true });
  const token = await createSession();
  const { repoId, commit } = await collectContext(token);
  console.log(`账号就绪；采信仓库=${repoId} 提交=${commit.slice(0, 8)}`);

  const profileDir = path.join(os.tmpdir(), `edge-cdp-${Date.now()}`);
  const edge = launchEdge(profileDir);
  const wsUrl = await waitForDevTools();
  const ws = await connect(wsUrl);
  const cdp = new Cdp(ws);

  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });

  const network = [];
  cdp.on((message) => {
    if (message.sessionId !== sessionId) return;
    if (message.method === "Network.requestWillBeSent") {
      const { requestId, request } = message.params;
      network.push({ requestId, url: request.url, method: request.method, status: null, responseBody: null });
    }
    if (message.method === "Network.responseReceived") {
      const entry = network.find((item) => item.requestId === message.params.requestId);
      if (entry) entry.status = message.params.response.status;
    }
  });

  await cdp.send("Page.enable", {}, sessionId);
  await cdp.send("Network.enable", {}, sessionId);
  await cdp.send("Runtime.enable", {}, sessionId);
  await cdp.send("Emulation.setDeviceMetricsOverride", { ...VIEWPORT, deviceScaleFactor: 1, mobile: false }, sessionId);
  // 在每次导航开始前写入令牌，避免被登录页拦截
  await cdp.send(
    "Page.addScriptToEvaluateOnNewDocument",
    { source: `window.localStorage.setItem('jit-token', ${JSON.stringify(token)});` },
    sessionId,
  );

  const pages = [
    { name: "repositories", label: "仓库管理", url: `?view=repositories&repo=${repoId}` },
    { name: "datasets", label: "数据集", url: `?view=datasets&repo=${repoId}` },
    { name: "training", label: "模型训练", url: `?view=training&repo=${repoId}` },
    { name: "evaluation", label: "模型评估与管理", url: `?view=evaluation&repo=${repoId}` },
    { name: "predict", label: "预测", url: `?view=predict&repo=${repoId}` },
    { name: "risks", label: "风险列表", url: `?view=risks&repo=${repoId}` },
    { name: "detail", label: "提交详情", url: `?view=detail&repo=${repoId}&commit=${commit}` },
    { name: "dashboard", label: "趋势概览", url: `?view=dashboard&repo=${repoId}` },
  ];

  const captured = [];
  for (const page of pages) {
    const before = network.length;
    await cdp.send("Page.navigate", { url: APP + page.url }, sessionId);
    await sleep(3500);
    const shot = await cdp.send("Page.captureScreenshot", { format: "png" }, sessionId);
    const file = path.join(OUT_DIR, `integration_${page.name}_main.png`);
    await writeFile(file, Buffer.from(shot.data, "base64"));
    const calls = network.slice(before).filter((item) => item.url.includes("/api/v1/"));
    captured.push({
      page: page.label,
      view: page.name,
      url: APP + page.url,
      screenshot: path.basename(file),
      apiCalls: calls.map((item) => ({ method: item.method, url: item.url, status: item.status })),
    });
    console.log(`已截图 ${page.label} -> ${path.basename(file)}（${calls.length} 个 API 调用）`);
  }

  await writeFile(EVIDENCE, JSON.stringify({ capturedAt: new Date().toISOString(), pages: captured }, null, 2), "utf8");
  console.log(`证据清单: ${EVIDENCE}`);

  ws.close();
  edge.kill();
  await sleep(500);
}

main().catch((error) => {
  console.error("采集失败:", error.message);
  process.exit(1);
});
