// 2-21 交互页逻辑：弹窗、过滤、POI 类型切换、画框查询、拖拽懒加载（防抖 + AbortController）
import { esc, PARK_FILTERS, POI_FILTERS, bboxFromCorners } from './logic.mjs';

const qs = new URLSearchParams(location.search);
const map = new maplibregl.Map({
  container: 'map',
  center: [104.065, 30.665],
  zoom: 12.2,
  minZoom: 10,
  maxZoom: 16,
  attributionControl: false,
  style: {
    version: 8,
    sources: {},
    layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#eef4f1' } }],
  },
});
window.__map = map;
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');

const $ = (id) => document.getElementById(id);
const setStatus = (t) => { $('status').textContent = t; };

let parksData = null, poisData = null, poisLoaded = false, mapReady = false;
let popup = null;
let drawMode = false, corners = [];
let quakeData = { type: 'FeatureCollection', features: [] };
let ctrl = null, debounceTimer = null;
let parkFilterKey = 'all';
let poiType = null;

function popupHtml(p, kind) {
  if (kind === 'park') {
    const name = p.name ? esc(p.name) : '未命名公园';
    const area = p.area_m2 ? Math.round(Number(p.area_m2)).toLocaleString('zh-CN') + ' m²' : '未知';
    return '<div class="pop"><b>' + name + '</b><br>面积：' + area + '<br>osm_id：' + esc(p.osm_id) + '</div>';
  }
  const name = p.name ? esc(p.name) : '未命名 POI';
  const cat = esc(p.amenity || p.tourism || p.shop || '未分类');
  return '<div class="pop"><b>' + name + '</b><br>类型：' + cat + '<br>osm_id：' + esc(p.osm_id) + '</div>';
}

function showPopup(lngLat, html) {
  if (popup) popup.remove();
  popup = new maplibregl.Popup({ offset: 10, maxWidth: '280px' }).setLngLat(lngLat).setHTML(html).addTo(map);
}

function applyParkFilter(key) {
  parkFilterKey = key;
  if (!mapReady) return;
  const expr = PARK_FILTERS[key];
  if (map.getLayer('parks-fill')) map.setFilter('parks-fill', expr);
  const n = key === 'all' ? 352 : key === 'big' ? 26 : 135;
  $('park-status').textContent = '当前公园过滤：' + ({ all: '全部', big: '≥ 10 万 m²', named: '仅带名称' }[key]) + '（' + n + ' 处）';
  if (popup) popup.remove();
}

function applyPoiFilter(type) {
  poiType = type;
  if (!mapReady || !poisLoaded) return;
  const expr = POI_FILTERS[type];
  if (map.getLayer('pois-circle')) map.setFilter('pois-circle', expr);
  const counts = { all: 6942, restaurant: 996, cafe: 385, hotel: 219, museum: 14 };
  $('poi-status').textContent = '当前 POI：' + type + '（' + counts[type] + ' 条）';
  if (popup) popup.remove();
}

async function ensurePois() {
  if (poisLoaded) return;
  $('poi-status').textContent = 'POI 按需加载中…';
  const url = new URL('data/pois.geojson', location.href).href;
  const res = await fetch(url);
  poisData = await res.json();
  poisLoaded = true;
  map.addSource('pois', { type: 'geojson', data: poisData });
  map.addLayer({
    id: 'pois-circle', type: 'circle', source: 'pois',
    paint: { 'circle-radius': 3.2, 'circle-color': '#0f766e', 'circle-opacity': 0.75, 'circle-stroke-width': 0.5, 'circle-stroke-color': '#ffffff' },
  });
  const cnt = poisData.features.length;
  $('poi-status').textContent = 'POI 已按需加载：' + cnt + ' 条（GeoJSON 1.75 MB，仅点击后请求）';
}

function buildQuakeSource() {
  if (map.getSource('quakes')) map.getSource('quakes').setData(quakeData);
  else {
    map.addSource('quakes', { type: 'geojson', data: quakeData });
    map.addLayer({
      id: 'quakes-circle', type: 'circle', source: 'quakes',
      paint: { 'circle-radius': ['interpolate', ['linear'], ['get', 'mag'], 4.5, 4, 6.0, 11], 'circle-color': '#dc2626', 'circle-opacity': 0.78, 'circle-stroke-width': 1, 'circle-stroke-color': '#7f1d1d' },
    });
  }
}

async function loadQuakes(bbox, sourceLabel) {
  if (ctrl) ctrl.abort();
  ctrl = new AbortController();
  const q = new URLSearchParams({ west: bbox.west, south: bbox.south, east: bbox.east, north: bbox.north, limit: 200 });
  setStatus('加载中：' + sourceLabel + ' …');
  try {
    const res = await fetch('/earthquakes?' + q.toString(), { signal: ctrl.signal });
    if (res.status === 422) { setStatus('参数不合法（422）：请检查 bbox 范围。'); return; }
    if (!res.ok) { setStatus('查询失败（' + res.status + '）：服务暂时不可用，请重试。'); return; }
    const data = await res.json();
    quakeData = { type: 'FeatureCollection', features: data.items.map((x) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [x.lon, x.lat] }, properties: x })) };
    buildQuakeSource();
    if (data.total === 0) {
      setStatus('范围内 0 条：当前范围内没有 M≥4.5 地震记录（不代表无地震风险）。bbox ' + bbox.west.toFixed(2) + '–' + bbox.east.toFixed(2) + '°E, ' + bbox.south.toFixed(2) + '–' + bbox.north.toFixed(2) + '°N');
    } else {
      setStatus('范围内 ' + data.total + ' 条，显示 ' + data.items.length + ' 条（' + sourceLabel + '）· bbox ' + bbox.west.toFixed(2) + '–' + bbox.east.toFixed(2) + '°E, ' + bbox.south.toFixed(2) + '–' + bbox.north.toFixed(2) + '°N');
    }
  } catch (err) {
    if (err && err.name === 'AbortError') return;  // 主动取消：静默忽略
    setStatus('查询失败：网络错误或超时（8 秒），请重试。');
    console.error(err);
  }
}

function setCornerMarker(c) {
  if (map.getSource('corners')) {
    const src = map.getSource('corners');
    const feats = src._data.features;
    feats.push({ type: 'Feature', geometry: { type: 'Point', coordinates: c }, properties: {} });
    src.setData({ type: 'FeatureCollection', features: feats });
  } else {
    map.addSource('corners', { type: 'geojson', data: { type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: c }, properties: {} }] } });
    map.addLayer({ id: 'corners-circle', type: 'circle', source: 'corners', paint: { 'circle-radius': 5, 'circle-color': '#f59e0b', 'circle-stroke-color': '#7c2d12', 'circle-stroke-width': 2 } });
  }
}

function clearCorners() {
  corners = [];
  if (map.getSource('corners')) map.getSource('corners').setData({ type: 'FeatureCollection', features: [] });
}

function toggleDraw() {
  drawMode = !drawMode;
  $('btn-draw').classList.toggle('active', drawMode);
  $('draw-hint').textContent = drawMode ? '画框模式：点击第一个角点，再点对角点（Esc 取消）' : '';
  clearCorners();
  if (!drawMode) setStatus('已退出画框模式');
}

map.on('load', async () => {
  const [parksRes, hospRes] = await Promise.all([
    fetch(new URL('data/parks.geojson', location.href).href).then((r) => r.json()),
    fetch(new URL('data/hospitals.geojson', location.href).href).then((r) => r.json()),
  ]);
  parksData = parksRes;
  map.addSource('parks', { type: 'geojson', data: parksData });
  map.addSource('hospitals', { type: 'geojson', data: hospRes });
  map.addLayer({
    id: 'hospitals-fill', type: 'fill', source: 'hospitals',
    paint: { 'fill-color': '#f59e0b', 'fill-opacity': 0.55, 'fill-outline-color': '#b45309' },
  });
  map.addLayer({
    id: 'parks-fill', type: 'fill', source: 'parks',
    paint: {
      'fill-color': ['step', ['to-number', ['get', 'area_m2']], '#cfe8c9', 10000, '#7fc97f', 1000000, '#2f8f4e'],
      'fill-opacity': 0.72,
      'fill-outline-color': '#2f6f3f',
    },
  });
  mapReady = true;
  applyParkFilter(parkFilterKey);

  // 弹窗：图层事件只拿当前渲染要素；过滤隐藏后不再命中
  map.on('click', 'parks-fill', (e) => {
    const f = e.features && e.features[0];
    if (!f) return;
    showPopup(e.lngLat, popupHtml(f.properties, 'park'));
  });
  map.on('click', 'pois-circle', (e) => {
    const f = e.features && e.features[0];
    if (!f) return;
    showPopup(e.lngLat, popupHtml(f.properties, 'poi'));
  });
  map.on('mouseenter', 'parks-fill', () => { map.getCanvas().style.cursor = 'pointer'; });
  map.on('mouseleave', 'parks-fill', () => { map.getCanvas().style.cursor = ''; });

  // 地图点击：画框两次角点 / 空白关闭弹窗
  map.on('click', (e) => {
    if (drawMode) {
      corners.push([e.lngLat.lng, e.lngLat.lat]);
      setCornerMarker([e.lngLat.lng, e.lngLat.lat]);
      if (corners.length === 1) {
        setStatus('已选第一个角点（' + corners[0][0].toFixed(4) + ', ' + corners[0][1].toFixed(4) + '），请点击对角点；Esc 取消');
      } else if (corners.length === 2) {
        const bbox = bboxFromCorners(corners[0], corners[1]);
        // 画出矩形
        if (map.getSource('draw-box')) {
          map.getSource('draw-box').setData({ type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[bbox.west, bbox.south], [bbox.east, bbox.south], [bbox.east, bbox.north], [bbox.west, bbox.north], [bbox.west, bbox.south]]] }, properties: {} });
        } else {
          map.addSource('draw-box', { type: 'geojson', data: { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[bbox.west, bbox.south], [bbox.east, bbox.south], [bbox.east, bbox.north], [bbox.west, bbox.north], [bbox.west, bbox.south]]] }, properties: {} } });
          map.addLayer({ id: 'draw-box-line', type: 'line', source: 'draw-box', paint: { 'line-color': '#2563eb', 'line-width': 2 } });
        }
        corners = [];
        drawMode = false;
        $('btn-draw').classList.remove('active');
        $('draw-hint').textContent = '';
        loadQuakes(bbox, '画框查询');
      }
      return;
    }
    if (popup) popup.remove();
  });

  // 拖拽懒加载：moveend + 300ms 防抖 + AbortController
  map.on('moveend', () => {
    if (qs.get('demo') === 'nodrag') return;
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      const b = map.getBounds();
      loadQuakes({ west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() }, '当前视野');
    }, 300);
  });

  // 首次加载：默认视野查询（14 条）与演示模式
  const demo = qs.get('demo');
  if (demo === 'maincity') {
    setStatus('准备演示：主城 bbox 0 条空状态…');
    await loadQuakes({ west: 104.0, south: 30.5, east: 104.2, north: 30.8 }, '画框查询（成都主城）');
  } else if (demo === 'big') {
    applyParkFilter('big');
    await loadQuakes({ west: 102.5, south: 29.5, east: 105.0, north: 31.5 }, '默认成都周边');
  } else {
    await loadQuakes({ west: 102.5, south: 29.5, east: 105.0, north: 31.5 }, '默认成都周边');
  }
  // 标记就绪
  const mark = () => {
    if (!window.__ready) {
      window.__ready = true;
      document.title = 'READY 2-21 交互页';
    }
  };
  if (map.loaded()) mark(); else map.once('idle', mark);
  setTimeout(mark, 3000);
});

// UI 绑定
$('btn-all').onclick = () => { $('btn-all').classList.add('active'); $('btn-big').classList.remove('active'); $('btn-named').classList.remove('active'); applyParkFilter('all'); };
$('btn-big').onclick = () => { $('btn-big').classList.add('active'); $('btn-all').classList.remove('active'); $('btn-named').classList.remove('active'); applyParkFilter('big'); };
$('btn-named').onclick = () => { $('btn-named').classList.add('active'); $('btn-all').classList.remove('active'); $('btn-big').classList.remove('active'); applyParkFilter('named'); };
$('btn-poi').onclick = async () => {
  try { await ensurePois(); } catch (e) { $('poi-status').textContent = 'POI 加载失败：' + e.message; }
};
$('btn-poi-all').onclick = () => { if (poisLoaded) applyPoiFilter('all'); else $('poi-status').textContent = '请先点击“加载 POI”'; };
$('btn-rest').onclick = () => { if (poisLoaded) applyPoiFilter('restaurant'); else $('poi-status').textContent = '请先点击“加载 POI”'; };
$('btn-cafe').onclick = () => { if (poisLoaded) applyPoiFilter('cafe'); else $('poi-status').textContent = '请先点击“加载 POI”'; };
$('btn-hotel').onclick = () => { if (poisLoaded) applyPoiFilter('hotel'); else $('poi-status').textContent = '请先点击“加载 POI”'; };
$('btn-museum').onclick = () => { if (poisLoaded) applyPoiFilter('museum'); else $('poi-status').textContent = '请先点击“加载 POI”'; };
$('btn-draw').onclick = () => toggleDraw();
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    if (popup) { popup.remove(); popup = null; }
    if (drawMode) { toggleDraw(); setStatus('已按 Esc 取消画框'); }
  }
});
