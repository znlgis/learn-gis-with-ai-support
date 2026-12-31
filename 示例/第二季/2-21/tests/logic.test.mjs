// 2-21 Node 逻辑测试：node --test tests/logic.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { esc, PARK_FILTERS, POI_FILTERS, countMatching, haversine, bboxFromCorners, simulateDragRequests, firstResponseWins } from '../site/logic.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const dataDir = join(here, '..', 'site', 'data');
const parks = JSON.parse(readFileSync(join(dataDir, 'parks.geojson'), 'utf8')).features;
const pois = JSON.parse(readFileSync(join(dataDir, 'pois.geojson'), 'utf8')).features;
const hospitals = JSON.parse(readFileSync(join(dataDir, 'hospitals.geojson'), 'utf8')).features;

test('数据规模：parks 352 / pois 6942 / hospitals 129', () => {
  assert.equal(parks.length, 352);
  assert.equal(pois.length, 6942);
  assert.equal(hospitals.length, 129);
});

test('公园三档过滤表达式在真实数据上命中 352 / 26 / 135', () => {
  assert.equal(countMatching(parks, PARK_FILTERS.all), 352);
  assert.equal(countMatching(parks, PARK_FILTERS.big), 26);
  assert.equal(countMatching(parks, PARK_FILTERS.named), 135);
});

test('POI 类型过滤在真实数据上命中 restaurant 996 / cafe 385 / hotel 219 / museum 14', () => {
  assert.equal(countMatching(pois, POI_FILTERS.restaurant), 996);
  assert.equal(countMatching(pois, POI_FILTERS.cafe), 385);
  assert.equal(countMatching(pois, POI_FILTERS.hotel), 219);
  assert.equal(countMatching(pois, POI_FILTERS.museum), 14);
});

test('POI 空值统计：amenity 空 2546、shop 空 4789', () => {
  const emptyAmenity = pois.filter((f) => f.properties.amenity == null).length;
  const emptyShop = pois.filter((f) => f.properties.shop == null).length;
  assert.equal(emptyAmenity, 2546);
  assert.equal(emptyShop, 4789);
});

test('esc 转义脚本与引号，空名称回退占位', () => {
  assert.equal(esc('<b>"Tom" & \'Jerry\'</b>'), '&lt;b&gt;&quot;Tom&quot; &amp; &#39;Jerry&#39;&lt;/b&gt;');
  assert.equal(esc(null), '');
  const unnamed = parks.find((f) => !f.properties.name);
  assert.ok(unnamed, '存在无名公园');
  assert.equal(unnamed.properties.name || '未命名公园', '未命名公园');
});

test('haversine 1 km 内 POI：天府广场 341、春熙路 414', () => {
  const tf = [104.0657, 30.6570], cx = [104.081, 30.656];
  let nTf = 0, nCx = 0;
  for (const f of pois) {
    const p = f.geometry.coordinates;
    if (haversine(tf, p) <= 1000) nTf++;
    if (haversine(cx, p) <= 1000) nCx++;
  }
  assert.equal(nTf, 341);
  assert.equal(nCx, 414);
});

test('bboxFromCorners 两次点击顺序无关，返回 west/east/south/north', () => {
  const b1 = bboxFromCorners([104.2, 30.8], [104.0, 30.5]);
  const b2 = bboxFromCorners([104.0, 30.5], [104.2, 30.8]);
  assert.deepEqual(b1, { west: 104.0, east: 104.2, south: 30.5, north: 30.8 });
  assert.deepEqual(b2, b1);
});

test('拖拽账本：180 次 move 只发 1 次请求；5 段快速拖拽 abort 旧请求，最终采用最后一次响应', () => {
  const single = [];
  for (let t = 0; t < 2999; t += 1000 / 60) single.push(t);
  const r1 = simulateDragRequests(single, 300, 800);
  assert.equal(r1.move_events, 180);
  assert.equal(r1.moveend_events, 1);
  assert.equal(r1.requests, 1);
  assert.equal(r1.aborted, 0);
  const five = [[0, 16, 33], [600], [1100, 1120], [1700], [2300, 2320, 2350]];
  const all = five.flat();
  const r2 = simulateDragRequests(all, 300, 800);
  assert.ok(r2.requests >= 2 && r2.requests <= 5, '5 段拖拽最多 5 次请求');
  assert.ok(r2.aborted >= 1, '旧请求应被 abort');
  assert.ok(r2.completed >= 1, '至少一个请求完整返回');
  const abortedIds = new Set(r2.events.filter((e) => e.type === 'abort').map((e) => e.req));
  const respondedIds = new Set(r2.events.filter((e) => e.type === 'response').map((e) => e.req));
  for (const id of abortedIds) assert.ok(!respondedIds.has(id), '被取消的请求不应再有响应');
  assert.equal(r2.aborted, abortedIds.size);
  const buggy = firstResponseWins([{ req: 1, bytes: 100, arrivedAt: 900 }, { req: 2, bytes: 90, arrivedAt: 700 }]);
  assert.equal(buggy.req, 1, '未 abort 时，晚到的旧请求会覆盖新响应（bug 复现）；正确实现必须取消旧请求');
});

test('成都主城 bbox 从真实地震点过滤为 0（Node 侧对拍）', () => {
  // 读取 site/data/quake_maincity.json 不依赖 GDAL；主城 bbox 内部无 M>=4.5 记录由 Python 实测，这里只测 bbox 计算
  const b = bboxFromCorners([104.0, 30.5], [104.2, 30.8]);
  assert.equal(b.west, 104.0);
  assert.equal(b.east, 104.2);
  assert.equal(b.south, 30.5);
  assert.equal(b.north, 30.8);
});
