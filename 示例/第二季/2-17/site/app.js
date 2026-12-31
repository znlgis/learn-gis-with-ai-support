/* 2-17 离线静态站：原生 Canvas 渲染成都公园、医院、主干道（无外部依赖） */
(function () {
  'use strict';
  const canvas = document.getElementById('map');
  const ctx = canvas.getContext('2d');
  const state = { roads: null, parks: null, hospitals: null, view: { cx: 104.06, cy: 30.675, scale: 3200 }, drag: null, hit: [] };
  const layerEls = {
    roads: { box: document.getElementById('toggle-roads'), count: document.getElementById('count-roads') },
    parks: { box: document.getElementById('toggle-parks'), count: document.getElementById('count-parks') },
    hospitals: { box: document.getElementById('toggle-hospitals'), count: document.getElementById('count-hospitals') }
  };
  const statsEl = document.getElementById('stats');
  const popup = document.getElementById('popup');
  const colors = { park: '#16a34a', parkStroke: '#166534', hospital: '#dc2626', road: '#f97316', roadMinor: '#fb923c', bg: '#eef2f7' };

  function project(lon, lat) {
    const k = Math.cos(state.view.cy * Math.PI / 180);
    return [canvas.width / 2 + (lon - state.view.cx) * state.view.scale * k, canvas.height / 2 - (lat - state.view.cy) * state.view.scale];
  }
  function unproject(px, py) {
    const k = Math.cos(state.view.cy * Math.PI / 180);
    return [state.view.cx + (px - canvas.width / 2) / (state.view.scale * k), state.view.cy - (py - canvas.height / 2) / state.view.scale];
  }
  function centroid(geom) {
    if (!geom) return null;
    if (geom.type === 'Point') return geom.coordinates;
    if (geom.type === 'Polygon') {
      const ring = geom.coordinates[0]; let x = 0, y = 0;
      for (let i = 0; i < ring.length - 1; i++) { x += ring[i][0]; y += ring[i][1]; }
      return [x / (ring.length - 1), y / (ring.length - 1)];
    }
    if (geom.type === 'MultiPolygon') {
      let best = null, bestArea = -1;
      geom.coordinates.forEach(function (poly) {
        const ring = poly[0]; let a = 0, x = 0, y = 0;
        for (let i = 0; i < ring.length - 1; i++) {
          const p = ring[i], q = ring[i + 1];
          const cr = p[0] * q[1] - q[0] * p[1];
          a += cr; x += (p[0] + q[0]) * cr; y += (p[1] + q[1]) * cr;
        }
        a = a / 2;
        if (Math.abs(a) > bestArea) { bestArea = Math.abs(a); best = [x / (6 * a), y / (6 * a)]; }
      });
      return best;
    }
    if (geom.type === 'LineString') return geom.coordinates[Math.floor(geom.coordinates.length / 2)];
    if (geom.type === 'MultiLineString') return geom.coordinates[0][0];
    return null;
  }
  function drawPolygon(geom, fill, stroke) {
    const rings = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
    rings.forEach(function (poly) {
      ctx.beginPath();
      poly.forEach(function (ring) {
        ring.forEach(function (pt, i) {
          const p = project(pt[0], pt[1]);
          if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
        });
        ctx.closePath();
      });
      ctx.fillStyle = fill; ctx.fill();
      ctx.strokeStyle = stroke; ctx.lineWidth = 0.8; ctx.stroke();
    });
  }
  function drawLine(geom, color, width) {
    const lines = geom.type === 'LineString' ? [geom.coordinates] : geom.coordinates;
    ctx.beginPath();
    lines.forEach(function (line) {
      line.forEach(function (pt, i) {
        const p = project(pt[0], pt[1]);
        if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
      });
    });
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineCap = 'round'; ctx.stroke();
  }
  function inView(lon, lat, pad) {
    return lon > state.view.cx - pad && lon < state.view.cx + pad && lat > state.view.cy - pad * 0.6 && lat < state.view.cy + pad * 0.6;
  }
  function render() {
    ctx.fillStyle = colors.bg; ctx.fillRect(0, 0, canvas.width, canvas.height);
    // 经纬网格
    ctx.strokeStyle = '#dbe4ee'; ctx.fillStyle = '#94a3b8'; ctx.font = '11px "Microsoft YaHei", sans-serif'; ctx.lineWidth = 1;
    const lon0 = Math.floor(state.view.cx - 0.16), lon1 = Math.ceil(state.view.cx + 0.16);
    const lat0 = Math.floor(state.view.cy - 0.11), lat1 = Math.ceil(state.view.cy + 0.11);
    for (let lon = lon0; lon <= lon1; lon += 0.04) {
      const p = project(lon, state.view.cy);
      ctx.beginPath(); ctx.moveTo(p[0], 0); ctx.lineTo(p[0], canvas.height); ctx.stroke();
    }
    for (let lon = Math.ceil(lon0 / 0.08) * 0.08; lon <= lon1; lon += 0.08) {
      const p = project(lon, state.view.cy);
      if (p[0] < 46 || p[0] > canvas.width - 46) continue;
      ctx.fillText(lon.toFixed(2) + '°E', p[0] - 18, canvas.height - 8);
    }
    for (let lat = lat0; lat <= lat1; lat += 0.04) {
      const p = project(state.view.cx, lat);
      ctx.beginPath(); ctx.moveTo(0, p[1]); ctx.lineTo(canvas.width, p[1]); ctx.stroke();
    }
    for (let lat = Math.ceil(lat0 / 0.08) * 0.08; lat <= lat1; lat += 0.08) {
      const p = project(state.view.cx, lat);
      if (p[1] < 24 || p[1] > canvas.height - 24) continue;
      ctx.fillText(lat.toFixed(2) + '°N', 6, p[1] + 12);
    }
    state.hit = [];
    if (state.roads && layerEls.roads.box.checked) {
      const feats = state.roads.features || [];
      feats.forEach(function (f) {
        if (!f.geometry) return;
        const c = centroid(f.geometry);
        if (c && !inView(c[0], c[1], 0.3)) return;
        drawLine(f.geometry, colors.road, 1.0);
      });
    }
    if (state.parks && layerEls.parks.box.checked) {
      (state.parks.features || []).forEach(function (f) {
        if (!f.geometry) return;
        drawPolygon(f.geometry, 'rgba(22, 163, 74, 0.42)', colors.parkStroke);
        const c = centroid(f.geometry);
        if (c) {
          const p = project(c[0], c[1]);
          ctx.beginPath(); ctx.arc(p[0], p[1], 3.2, 0, Math.PI * 2); ctx.fillStyle = colors.park; ctx.fill();
          state.hit.push({ type: 'parks', x: p[0], y: p[1], props: f.properties, lonlat: c });
        }
      });
    }
    if (state.hospitals && layerEls.hospitals.box.checked) {
      (state.hospitals.features || []).forEach(function (f) {
        if (!f.geometry) return;
        const c = centroid(f.geometry);
        if (!c) return;
        const p = project(c[0], c[1]);
        ctx.beginPath();
        ctx.moveTo(p[0], p[1] - 4.5); ctx.lineTo(p[0] + 4.5, p[1]); ctx.lineTo(p[0], p[1] + 4.5); ctx.lineTo(p[0] - 4.5, p[1]); ctx.closePath();
        ctx.fillStyle = colors.hospital; ctx.fill(); ctx.strokeStyle = '#7f1d1d'; ctx.lineWidth = 0.7; ctx.stroke();
        state.hit.push({ type: 'hospitals', x: p[0], y: p[1], props: f.properties, lonlat: c });
      });
    }
  }
  function showPopup(hit) {
    if (!hit) { popup.hidden = true; return; }
    const p = hit.props || {};
    const name = p.name && String(p.name).trim() ? p.name : '（无名称）';
    const lines = ['<strong>' + name + '</strong>'];
    if (hit.type === 'parks') {
      lines.push('图层：公园（parks）');
      if (p.leisure) lines.push('leisure：' + p.leisure);
      if (p.area_m2) lines.push('面积：' + Math.round(Number(p.area_m2)).toLocaleString() + ' m²');
    } else {
      lines.push('图层：医院（hospitals）');
      if (p.amenity) lines.push('amenity：' + p.amenity);
      if (p.healthcare) lines.push('healthcare：' + p.healthcare);
      if (p.emergency) lines.push('急救：' + p.emergency);
      if (p.area_m2) lines.push('占地：' + Math.round(Number(p.area_m2)).toLocaleString() + ' m²');
    }
    lines.push('位置：' + hit.lonlat[0].toFixed(4) + '°E, ' + hit.lonlat[1].toFixed(4) + '°N（质心近似）');
    popup.innerHTML = lines.join('<br>');
    popup.hidden = false;
  }
  function updateStats() {
    const n = function (o) { return o && o.features ? o.features.length : 0; };
    layerEls.roads.count.textContent = '(' + n(state.roads) + ')';
    layerEls.parks.count.textContent = '(' + n(state.parks) + ')';
    layerEls.hospitals.count.textContent = '(' + n(state.hospitals) + ')';
    statsEl.textContent = '道路 ' + n(state.roads) + ' · 公园 ' + n(state.parks) + ' · 医院 ' + n(state.hospitals) + ' · 离线本地数据';
  }
  function fit() {
    state.view.cx = 104.06; state.view.cy = 30.675; state.view.scale = 2500; render();
  }
  ['roads', 'parks', 'hospitals'].forEach(function (key) {
    layerEls[key].box.addEventListener('change', render);
  });
  document.getElementById('btn-reset').addEventListener('click', fit);
  document.getElementById('btn-fit').addEventListener('click', fit);
  canvas.addEventListener('wheel', function (e) {
    e.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const px = (e.clientX - rect.left) * canvas.width / rect.width;
    const py = (e.clientY - rect.top) * canvas.height / rect.height;
    const before = unproject(px, py);
    const factor = e.deltaY < 0 ? 1.18 : 1 / 1.18;
    state.view.scale = Math.max(700, Math.min(20000, state.view.scale * factor));
    const after = unproject(px, py);
    state.view.cx += before[0] - after[0];
    state.view.cy += before[1] - after[1];
    render();
  }, { passive: false });
  canvas.addEventListener('mousedown', function (e) { state.drag = { x: e.clientX, y: e.clientY, cx: state.view.cx, cy: state.view.cy }; });
  window.addEventListener('mouseup', function () { state.drag = null; });
  window.addEventListener('mousemove', function (e) {
    if (!state.drag) return;
    const rect = canvas.getBoundingClientRect();
    const k = Math.cos(state.view.cy * Math.PI / 180);
    state.view.cx = state.drag.cx - (e.clientX - state.drag.x) * canvas.width / rect.width / (state.view.scale * k);
    state.view.cy = state.drag.cy + (e.clientY - state.drag.y) * canvas.height / rect.height / state.view.scale;
    render();
  });
  canvas.addEventListener('click', function (e) {
    const rect = canvas.getBoundingClientRect();
    const px = (e.clientX - rect.left) * canvas.width / rect.width;
    const py = (e.clientY - rect.top) * canvas.height / rect.height;
    let best = null, bestD = 14;
    state.hit.forEach(function (h) {
      const d = Math.hypot(h.x - px, h.y - py);
      if (d < bestD) { bestD = d; best = h; }
    });
    showPopup(best);
  });
  function load(url) {
    return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + ' ' + r.status); return r.json(); });
  }
  Promise.all([load('data/roads_major.geojson'), load('data/parks.geojson'), load('data/hospitals.geojson')])
    .then(function (res) {
      state.roads = res[0]; state.parks = res[1]; state.hospitals = res[2];
      updateStats(); fit();
      window.__SITE_READY__ = true;
      document.documentElement.setAttribute('data-ready', '1');
    })
    .catch(function (err) {
      statsEl.textContent = '数据加载失败：' + err.message;
      ctx.fillStyle = '#b91c1c'; ctx.font = '16px "Microsoft YaHei", sans-serif';
      ctx.fillText('数据加载失败，请通过本地 HTTP 服务访问（不要用 file:// 直接打开）', 40, 80);
    });
})();
