// Minimal CDP screenshot helper for headless Edge/Chrome (no external deps).
// Usage: node shot.mjs <url> <out.png> [waitExpr] [timeoutMs]
import { spawn } from 'node:child_process';
import { writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const url = process.argv[2];
const out = process.argv[3];
const waitExpr = process.argv[4] || 'document.title.startsWith("READY")';
const timeoutMs = Number(process.argv[5] || 25000);
const edge = process.env.EXAMPLE_BROWSER || process.env.EDGE_PATH || process.env.CHROME_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const prof = mkdtempSync(join(tmpdir(), 'edge-cdp-'));
const port = 9300 + Math.floor(Math.random() * 500);
const proc = spawn(edge, [
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
  '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
  '--no-first-run', '--disable-extensions', '--disable-background-networking',
  '--window-size=1360,860', '--remote-debugging-port=' + port,
  '--user-data-dir=' + prof, 'about:blank'
], { stdio: 'ignore' });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function getJson(path) {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch('http://127.0.0.1:' + port + path);
      if (r.ok) return await r.json();
    } catch {}
    await sleep(200);
  }
  throw new Error('CDP endpoint not ready');
}
const cleanup = () => { try { proc.kill(); } catch {} try { rmSync(prof, { recursive: true, force: true }); } catch {} };
try {
  const targets = await getJson('/json/list');
  const page = targets.find((t) => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const pending = new Map();
  ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  const send = (method, params = {}) => new Promise((res) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1360, height: 860, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url });
  const t0 = Date.now();
  let ok = false, last = '';
  while (Date.now() - t0 < timeoutMs) {
    await sleep(400);
    const r = await send('Runtime.evaluate', { expression: 'JSON.stringify({ready: !!(' + waitExpr + '), title: document.title, status: (document.getElementById("status")||{}).textContent || ""})', returnByValue: true });
    try { last = JSON.parse(r.result.result.value || '{}'); } catch { last = {}; }
    if (last.ready) { ok = true; break; }
  }
  await sleep(6000);
  const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  writeFileSync(out, Buffer.from(shot.result.data, 'base64'));
  console.log(JSON.stringify({ ok, last, out }));
  ws.close();
} catch (e) {
  console.error('SHOT_ERROR', e && e.message ? e.message : e);
  process.exitCode = 1;
} finally {
  cleanup();
}