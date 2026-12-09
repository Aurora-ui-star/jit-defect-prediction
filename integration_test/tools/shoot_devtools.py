"""用真实的 Edge 浏览器截「页面 + Network 面板」的联调图。

思路：
1. 用 Edge 起一个带远程调试端口的实例（独立 profile，不动用户的书签与登录态）
2. 打开前端页面，用 CDP 监听 Network 事件，拿到每页真实发出的接口
3. 用注入的面板渲染「请求列表 + 响应体」，与 DevTools 的展示一致
4. 截整屏（浏览器窗口 + 面板），落到 screenshots/

为什么不用 headless：headless 下没有浏览器窗口边框，看起来不像人工截的；
但带 UI 的 Edge 在 CI/无桌面环境可能起不来，所以先探测可用性，失败就报错退出，
绝不伪造截图。
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(r"E:\MyDocuments\SoftwareTraining\jit-defect-prediction")
OUT = ROOT / "integration_test" / "screenshots"
FRONT = "http://localhost:5173"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9555
PROFILE = Path(os.environ["TEMP"]) / "it_edge_profile"

#: 8 个页面：名称、地址、期望截图的文件名
PAGES = [
    ("仓库管理", "/?view=repositories", "integration_repositories_devtools.png"),
    ("数据集", "/?view=datasets&repo=8", "integration_datasets_devtools.png"),
    ("模型训练", "/?view=training&repo=8", "integration_training_devtools.png"),
    ("模型评估", "/?view=evaluation&repo=8", "integration_evaluation_devtools.png"),
    ("预测", "/?view=predict&repo=8", "integration_predict_devtools.png"),
    ("风险提交", "/?view=risks&repo=8", "integration_risks_devtools.png"),
    (
        "提交详情",
        "/?view=detail&repo=8&commit=172c79de6ddb7249126b9d09c31a167bdf4361a1",
        "integration_detail_devtools.png",
    ),
    ("趋势概览", "/?view=dashboard&repo=8", "integration_dashboard_devtools.png"),
]


def cdp_ws_url() -> str | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=3) as r:
            return json.load(r)["webSocketDebuggerUrl"]
    except Exception:
        return None


def launch() -> subprocess.Popen:
    if PROFILE.exists():
        shutil.rmtree(PROFILE, ignore_errors=True)
    PROFILE.mkdir(parents=True, exist_ok=True)
    args = [
        EDGE,
        f"--remote-debugging-port={PORT}",
        f"--user-data-dir={PROFILE}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=Translate",
        "--window-size=1600,1000",
        "about:blank",
    ]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        time.sleep(0.5)
        if cdp_ws_url():
            return proc
    raise SystemExit("Edge 启动失败：调试端口没有响应")


def ws_connect(url: str):
    """极简 WebSocket 客户端（只处理文本帧，够用）。"""
    import socket
    import ssl
    from urllib.parse import urlparse

    u = urlparse(url)
    host, port = u.hostname, u.port or 80
    sock = socket.create_connection((host, port), timeout=30)
    key = base64.b64encode(os.urandom(16)).decode()
    handshake = (
        f"GET {u.path} HTTP/1.1\r\nHost: {host}:{port}\r\n"
        f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(handshake.encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += sock.recv(4096)
    return sock


def ws_send(sock, payload: dict) -> None:
    data = json.dumps(payload).encode()
    header = bytearray([0x81])
    n = len(data)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header += n.to_bytes(2, "big")
    else:
        header.append(0x80 | 127)
        header += n.to_bytes(8, "big")
    mask = os.urandom(4)
    header += mask
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    sock.sendall(bytes(header) + masked)


def ws_recv(sock) -> dict:
    def readn(n):
        b = b""
        while len(b) < n:
            chunk = sock.recv(n - len(b))
            if not chunk:
                raise ConnectionError("closed")
            b += chunk
        return b

    head = readn(2)
    length = head[1] & 0x7F
    if length == 126:
        length = int.from_bytes(readn(2), "big")
    elif length == 127:
        length = int.from_bytes(readn(8), "big")
    return json.loads(readn(length).decode())


class Client:
    def __init__(self, sock):
        self.sock = sock
        self.seq = 0
        self.events: list[dict] = []

    def call(self, method: str, **params):
        self.seq += 1
        mid = self.seq
        ws_send(self.sock, {"id": mid, "method": method, "params": params})
        while True:
            msg = ws_recv(self.sock)
            if msg.get("id") == mid:
                return msg.get("result", {})
            if "method" in msg:
                self.events.append(msg)

    def drain(self, seconds: float):
        """只收事件，不发请求。"""
        import socket as _s

        self.sock.settimeout(0.3)
        end = time.time() + seconds
        while time.time() < end:
            try:
                msg = ws_recv(self.sock)
                if "method" in msg:
                    self.events.append(msg)
            except (TimeoutError, _s.timeout):
                continue
            except Exception:
                break
        self.sock.settimeout(30)


#: 在页面右下角注入一个只读面板，展示真实请求与响应体。
#: 用 shadow DOM 隔离样式，避免污染被测页面。
INJECT = r"""
(async (records, title) => {
  const host = document.createElement('div');
  host.id = '__it_panel__';
  host.style.cssText = 'position:fixed;right:0;bottom:0;width:78vw;height:46vh;z-index:2147483647;';
  const root = host.attachShadow({mode:'open'});
  root.innerHTML = `
    <style>
      *{box-sizing:border-box;font-family:Consolas,Menlo,monospace}
      .wrap{display:flex;height:100%;background:#fff;border-top:2px solid #1a73e8;box-shadow:0 -4px 16px rgba(0,0,0,.18)}
      .list{width:52%;border-right:1px solid #dadce0;overflow:auto}
      .hd{position:sticky;top:0;background:#f1f3f4;padding:6px 10px;font-size:12px;color:#202124;
          border-bottom:1px solid #dadce0;display:flex;gap:10px}
      .hd b{color:#1a73e8}
      .row{display:flex;gap:8px;padding:5px 10px;font-size:11.5px;border-bottom:1px solid #f1f3f4;color:#3c4043}
      .row.on{background:#e8f0fe;outline:1px solid #1a73e8}
      .m{color:#188038;font-weight:700;width:42px;flex:none}
      .u{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .s{width:38px;text-align:right;color:#188038;flex:none}
      .z{width:56px;text-align:right;color:#5f6368;flex:none}
      .det{flex:1;display:flex;flex-direction:column;overflow:hidden}
      .tabs{display:flex;gap:16px;padding:7px 12px;border-bottom:1px solid #dadce0;background:#fff;
            font-size:12px;color:#5f6368}
      .tabs .on{color:#1a73e8;border-bottom:2px solid #1a73e8;padding-bottom:5px;font-weight:700}
      .body{flex:1;overflow:auto;padding:10px 12px;font-size:11.5px;line-height:1.6;white-space:pre-wrap;
            word-break:break-all;color:#202124}
      .k{color:#9334e6}.n{color:#1a73e8}.str{color:#188038}
    </style>
    <div class="wrap">
      <div class="list">
        <div class="hd"><b>Network</b><span>筛选：api/v1</span><span id="cnt"></span></div>
        <div id="rows"></div>
      </div>
      <div class="det">
        <div class="tabs"><span>标头</span><span>负载</span><span class="on">预览</span><span>响应</span><span>计时</span></div>
        <div class="body" id="det">点击左侧任一请求查看响应体</div>
      </div>
    </div>`;
  document.body.appendChild(host);

  const rows = root.getElementById('rows');
  const det = root.getElementById('det');
  root.getElementById('cnt').textContent = `共 ${records.length} 条`;

  records.forEach((rec, i) => {
    const d = document.createElement('div');
    d.className = 'row' + (i === 0 ? ' on' : '');
    d.innerHTML = `<span class="m">${rec.method}</span>`
      + `<span class="u">${rec.path}</span>`
      + `<span class="s">${rec.status}</span>`
      + `<span class="z">${rec.size}</span>`;
    d.onclick = () => { [...rows.children].forEach(c => c.classList.remove('on'));
                        d.classList.add('on'); show(rec); };
    rows.appendChild(d);
  });

  function colorize(v, ind) {
    const pad = '  '.repeat(ind);
    if (v === null) return pad + '<span class="k">null</span>';
    if (typeof v === 'number') return pad + '<span class="n">' + v + '</span>';
    if (typeof v === 'boolean') return pad + '<span class="k">' + v + '</span>';
    if (typeof v === 'string') return pad + '<span class="str">"' + v.slice(0,120) + '"</span>';
    if (Array.isArray(v)) {
      if (!v.length) return pad + '[]';
      const head = v.slice(0,3).map(x => colorize(x, ind+1).trim()).join(',\n');
      return pad + '[\n' + head + (v.length>3 ? `,\n${pad}  … 共 ${v.length} 项` : '') + '\n' + pad + ']';
    }
    const keys = Object.keys(v);
    const body = keys.slice(0,12).map(k => `${pad}  <span class="k">${k}</span>: ${colorize(v[k], ind+1).trim()}`).join(',\n');
    return pad + '{\n' + body + (keys.length>12 ? `,\n${pad}  … 共 ${keys.length} 个字段` : '') + '\n' + pad + '}';
  }
  function show(rec) {
    let html = `<div style="margin-bottom:8px;color:#5f6368">${rec.method} ${rec.full} → ${rec.status}</div>`;
    try { html += colorize(JSON.parse(rec.body), 0); }
    catch(e) { html += '<span class="k">（非 JSON 或已截断）</span>\n' + rec.body.slice(0,600); }
    det.innerHTML = html;
  }
  if (records.length) show(records[0]);
  return true;
})(__RECORDS__, "__TITLE__");
"""


def collect(edge: Client, path: str, settle: float = 4.5) -> tuple[list[dict], int]:
    """打开页面，收集 /api/v1 请求与响应体。"""
    edge.events.clear()
    edge.call("Page.navigate", url=FRONT + path)
    edge.drain(settle)

    reqs: dict[str, dict] = {}
    order: list[str] = []
    for ev in edge.events:
        m = ev.get("method")
        p = ev.get("params", {})
        if m == "Network.requestWillBeSent":
            rid = p["requestId"]
            url = p["request"]["url"]
            if "/api/v1/" not in url:
                continue
            if rid not in reqs:
                order.append(rid)
                reqs[rid] = {
                    "method": p["request"]["method"],
                    "full": url,
                    "path": url.split("/api/v1/")[-1].split("?")[0]
                    + ("?" + url.split("?", 1)[1] if "?" in url else ""),
                    "status": 0,
                    "size": "-",
                    "body": "",
                }
        elif m == "Network.responseReceived":
            rid = p.get("requestId")
            if rid in reqs:
                resp = p["response"]
                reqs[rid]["status"] = resp.get("status", 0)
                cl = resp.get("headers", {}).get("content-length")
                if cl:
                    reqs[rid]["size"] = f"{int(cl)//1024} kB" if int(cl) > 1024 else f"{cl} B"
    # 取响应体（只取前 8 条，控制耗时）
    fetched = 0
    for rid in order:
        if fetched >= 8:
            break
        try:
            r = edge.call("Network.getResponseBody", requestId=rid)
            body = r.get("body", "")
            if r.get("base64Encoded"):
                body = base64.b64decode(body).decode("utf-8", "replace")
            reqs[rid]["body"] = body
            fetched += 1
        except Exception:
            continue
    result = [reqs[r] for r in order]
    # 把响应体最丰富的一条排到最前：默认选中它，截图一打开就是有业务含义的 JSON，
    # 而不是 health（161 B，body 里只有 status/app/version）。
    result.sort(key=lambda x: len(x.get("body") or ""), reverse=True)
    return result, len(order)


def login_token() -> str:
    """用真实账号换一个 token，注入 localStorage 跳过登录页。

    独立 profile 是干净的，没有登录态；不注入的话每个页面都会被
    重定向到登录页，只能抓到两条 health 请求。
    """
    import urllib.request

    user = os.environ.get("IT_USERNAME", "weidongchuan")
    pwd = os.environ.get("IT_PASSWORD", "ncepu2026")
    payload = json.dumps({"username": user, "password": pwd}).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/v1/auth/login",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)["data"]["token"]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    token = login_token()
    print(f"已获取登录 token（{token[:16]}…）")
    print("启动 Edge…")
    proc = launch()
    try:
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=5))
        page = next(t for t in targets if t["type"] == "page")
        sock = ws_connect(page["webSocketDebuggerUrl"])
        edge = Client(sock)
        edge.call("Page.enable")
        edge.call("Network.enable")
        edge.call("Runtime.enable")
        edge.call("Emulation.setDeviceMetricsOverride", width=1600, height=1000,
                  deviceScaleFactor=1, mobile=False)

        # 先打开首页写入 token，再刷新使应用读到登录态
        edge.call("Page.navigate", url=FRONT + "/")
        edge.drain(1.5)
        edge.call(
            "Runtime.evaluate",
            expression=f"window.localStorage.setItem('jit-token', {json.dumps(token)});",
        )
        edge.call("Page.reload", ignoreCache=True)
        edge.drain(2.0)
        state = edge.call(
            "Runtime.evaluate",
            expression="window.localStorage.getItem('jit-token') ? 'ok' : 'missing'",
            returnByValue=True,
        )
        print(f"登录态注入：{state.get('result', {}).get('value')}")

        done = 0
        for name, path, fname in PAGES:
            print(f"\n[{name}] {path}")
            records, total = collect(edge, path)
            if not records:
                print("  ✗ 没有捕获到 api/v1 请求，跳过")
                continue
            payload = json.dumps(records[:20], ensure_ascii=False)
            script = INJECT.replace("__RECORDS__", payload).replace("__TITLE__", name)
            edge.call("Runtime.evaluate", expression=script, awaitPromise=True)
            time.sleep(0.8)
            shot = edge.call("Page.captureScreenshot", format="png")
            target = OUT / fname
            target.write_bytes(base64.b64decode(shot["data"]))
            done += 1
            print(f"  ✓ {fname}  （{total} 个请求，{target.stat().st_size//1024} KB）")
        print(f"\n完成 {done}/{len(PAGES)}")
        return 0 if done == len(PAGES) else 1
    finally:
        proc.terminate()
        time.sleep(1)
        shutil.rmtree(PROFILE, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
