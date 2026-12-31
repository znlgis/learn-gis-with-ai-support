// 2-21 纯函数交互逻辑：浏览器与 Node 测试共用（ES module）
export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export const PARK_FILTERS = {
  all: null,
  big: [">=", ["to-number", ["get", "area_m2"]], 100000],
  named: ["!=", ["get", "name"], null],
};

export const POI_FILTERS = {
  all: null,
  restaurant: ["==", ["get", "amenity"], "restaurant"],
  cafe: ["==", ["get", "amenity"], "cafe"],
  hotel: ["==", ["get", "tourism"], "hotel"],
  museum: ["==", ["get", "tourism"], "museum"],
};

// 简化版表达式求值（只覆盖本集使用的 get / to-number / == / != / >=），用于 Node 对拍真实数据与前端逻辑一致性
export function evalExpr(expr, props) {
  if (expr === null || expr === undefined) return true;
  const [op, a, b] = expr;
  if (op === "get") return props[a] ?? null;
  if (op === "to-number") { const v = Number(evalExpr(a, props)); return Number.isFinite(v) ? v : 0; }
  if (op === "==") return evalExpr(a, props) === b;
  if (op === "!=") return evalExpr(a, props) !== b;
  if (op === ">=") return Number(evalExpr(a, props)) >= Number(b);
  throw new Error("unsupported expr " + op);
}

export function countMatching(features, expr) {
  let n = 0;
  for (const f of features) if (evalExpr(expr, f.properties)) n++;
  return n;
}

export function haversine(a, b, R = 6371008.8) {
  const toRad = Math.PI / 180;
  const p1 = a[1] * toRad, p2 = b[1] * toRad;
  const dp = p2 - p1, dl = (b[0] - a[0]) * toRad;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

export function bboxFromCorners(a, b) {
  return {
    west: Math.min(a[0], b[0]), east: Math.max(a[0], b[0]),
    south: Math.min(a[1], b[1]), north: Math.max(a[1], b[1]),
  };
}

// 生成模拟拖拽的请求账本：moves 为每次移动事件的时刻(ms)，防抖 300ms，每次真正发请求前 abort 上一个未完成请求。
export function simulateDragRequests(movesMs, debounceMs = 300, latencyMs = 800) {
  const events = [];
  let timer = null, lastEnd = null, pending = null;
  let seq = 0, emitted = 0, completed = 0, aborted = 0, maxConcurrent = 0;
  const inFlight = new Set();
  const push = (t, type, extra = {}) => events.push({ t, type, ...extra });
  for (const mv of movesMs) push(mv, "move");
  // 简化模型：每 500ms 无新 move 视为一次 moveend
  let start = 0;
  for (let i = 1; i <= movesMs.length; i++) {
    const endHere = i === movesMs.length || movesMs[i] - movesMs[i - 1] > 500;
    if (endHere) {
      const endT = movesMs[i - 1] + 50;
      push(endT, "moveend");
      // 300ms 防抖：期间新 moveend 会重置；此处按"一次拖拽段"直接计一次
      const reqT = endT + debounceMs;
      if (pending && pending.doneAt > reqT) { pending.aborted = true; aborted++; push(reqT, "abort", { req: pending.id }); inFlight.delete(pending.id); }
      const req = { id: ++seq, start: reqT, doneAt: reqT + latencyMs, aborted: false };
      emitted++; pending = req; inFlight.add(req.id); maxConcurrent = Math.max(maxConcurrent, inFlight.size);
      push(reqT, "request", { req: req.id });
      // 完成事件（若非 abort）
      // 这里仅登记；最终由 doneAt 计算
    }
  }
  // 标记完成的请求
  const reqs = events.filter((e) => e.type === "request").map((e) => ({ id: e.req, start: e.t, doneAt: e.t + latencyMs }));
  const abortedIds = new Set(events.filter((e) => e.type === "abort").map((e) => e.req));
  for (const r of reqs) { if (!abortedIds.has(r.id)) { completed++; push(r.doneAt, "response", { req: r.id }); } }
  events.sort((a, b) => a.t - b.t || (a.type < b.type ? -1 : 1));
  return { move_events: movesMs.length, moveend_events: events.filter((e) => e.type === "moveend").length, requests: emitted, aborted, completed, maxConcurrent, events };
}

export function firstResponseWins(responses) {
  // responses: [{req, bytes, arrivedAt}]；返回最终展示的结果，模拟若不 abort 的旧响应覆盖
  if (!responses.length) return null;
  const sorted = [...responses].sort((a, b) => a.arrivedAt - b.arrivedAt);
  return sorted[sorted.length - 1];
}
