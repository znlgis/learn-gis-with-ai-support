/* 1-12 最小 WebGIS：Leaflet 1.9.4 + 本地 GeoJSON；全部逻辑可读、无构建步骤、无密钥。
 * 说明：GeoServer WMS 叠加为预演可选功能（依赖 1-11 的 8080 服务），默认关闭，不影响离线演示。
 */
(function () {
  'use strict';
  var statusEl = document.getElementById('status');
  var appState = { parks: null, hospitals: null, roads: null, errors: [], wms: 'off' };
  window.__APP_STATE = appState;

  function setStatus() {
    var counts = {};
    if (appState.parks !== null) counts.parks = appState.parks;
    if (appState.hospitals !== null) counts.hospitals = appState.hospitals;
    if (appState.roads !== null) counts.roads = appState.roads;
    statusEl.setAttribute('data-counts', JSON.stringify(counts));
    statusEl.setAttribute('data-errors', JSON.stringify(appState.errors));
    if (appState.errors.length) {
      statusEl.className = 'error';
      statusEl.textContent = '加载失败：' + appState.errors.join('；');
      return;
    }
    var parts = [];
    if (appState.parks !== null) parts.push('公园 ' + appState.parks + ' 个');
    if (appState.hospitals !== null) parts.push('医院 ' + appState.hospitals + ' 家');
    if (appState.roads !== null) parts.push('主要道路 ' + appState.roads + ' 条');
    statusEl.textContent = parts.length ? ('已加载：' + parts.join(' · ')) : '图层加载中…';
  }

  function showFatal(msg) {
    appState.errors.push(msg);
    setStatus();
    var mapEl = document.getElementById('map');
    mapEl.innerHTML = '<div style="padding:24px;color:#991b1b">地图初始化失败：' + msg + '（请检查 vendor/leaflet.js 是否存在，或改用 HTTP 服务打开页面）</div>';
  }

  if (typeof L === 'undefined') { showFatal('Leaflet 未加载，请确认 vendor/leaflet.js 存在'); return; }

  var map = L.map('map', { zoomControl: true, preferCanvas: true }).setView([30.67, 104.07], 12);

  // 底图：可关闭；关闭后仍可离线显示本地矢量图层
  var osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '© OpenStreetMap contributors'
  });
  var blank = L.layerGroup();

  var parksLayer = L.layerGroup();
  var hospitalsLayer = L.layerGroup();
  var roadsLayer = L.layerGroup();

  // 若 URL 带 ?basemap=0，默认不加载 OSM 瓦片（离线/内网截图）
  var useBasemap = !/[?&]basemap=0/.test(window.location.search);
  var base = {};
  base['OSM 底图（需联网）'] = osm;
  base['空白底图（离线）'] = blank;
  if (useBasemap) { osm.addTo(map); } else { blank.addTo(map); }

  function load(url) {
    return fetch(url, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(url + ' → HTTP ' + r.status);
      return r.json();
    });
  }

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function parkPopup(p) {
    var name = p.name ? esc(p.name) : '未命名公园';
    var ha = (p.area_m2 !== undefined && p.area_m2 !== null && p.area_m2 !== '') ? (Number(p.area_m2) / 1e4).toFixed(1) + ' 公顷' : '面积未知';
    return '<b>' + name + '</b><br>面积：' + ha + (p.leisure ? '<br>类型：' + esc(p.leisure) : '');
  }

  function hospitalPopup(p) {
    var name = p.name ? esc(p.name) : '未命名医院';
    var em = p.emergency === 'yes' ? '有急诊' : (p.emergency ? esc(p.emergency) : '急诊信息未知');
    return '<b>' + name + '</b><br>急诊：' + em;
  }

  function roadPopup(p) {
    return '<b>' + (p.name ? esc(p.name) : '未命名道路') + '</b><br>' + (p.highway ? esc(p.highway) : '');
  }

  load('data/parks.geojson').then(function (d) {
    appState.parks = d.features.length;
    L.geoJSON(d, {
      style: { color: '#92400e', weight: 1.5, fillColor: '#f59e0b', fillOpacity: 0.55 },
      onEachFeature: function (f, layer) { layer.bindPopup(parkPopup(f.properties)); },
      pointToLayer: function (f, latlng) { return L.circleMarker(latlng, { radius: 4, color: '#92400e', fillColor: '#f59e0b', fillOpacity: 0.7 }); }
    }).addTo(parksLayer);
    setStatus();
  }).catch(function (e) { appState.errors.push('parks: ' + e.message); setStatus(); });

  load('data/hospitals.geojson').then(function (d) {
    appState.hospitals = d.features.length;
    L.geoJSON(d, {
      // 医院在源数据中是面：转成面中心圆点，弹窗显示字段
      pointToLayer: function (f, latlng) { return L.circleMarker(latlng, { radius: 5, color: '#991b1b', fillColor: '#ef4444', fillOpacity: 0.85, weight: 1.5 }); },
      style: { color: '#991b1b', fillColor: '#ef4444', fillOpacity: 0.25, weight: 1 },
      onEachFeature: function (f, layer) { layer.bindPopup(hospitalPopup(f.properties)); }
    }).addTo(hospitalsLayer);
    setStatus();
  }).catch(function (e) { appState.errors.push('hospitals: ' + e.message); setStatus(); });

  load('data/roads_major.geojson').then(function (d) {
    appState.roads = d.features.length;
    L.geoJSON(d, {
      style: function (f) {
        var hwy = f.properties.highway;
        return { color: (hwy === 'trunk' || hwy === 'primary') ? '#1d4ed8' : '#64748b', weight: 2, opacity: 0.7 };
      },
      onEachFeature: function (f, layer) { layer.bindPopup(roadPopup(f.properties)); }
    }).addTo(roadsLayer);
    setStatus();
  }).catch(function (e) { appState.errors.push('roads: ' + e.message); setStatus(); });

  parksLayer.addTo(map);
  hospitalsLayer.addTo(map);
  roadsLayer.addTo(map);

  // 图层控件：基必须传 L.Layer 实例（osm / blank），不能传 map 对象
  L.control.layers(base, {
    '公园（面）': parksLayer,
    '医院（面+点）': hospitalsLayer,
    '主要道路': roadsLayer
  }, { collapsed: false, position: 'topright' }).addTo(map);

  // 图例（Leaflet 1.9 无内置图例控件，这里手写一个简单控件）
  var Legend = L.Control.extend({
    options: { position: 'bottomright' },
    onAdd: function () {
      var div = L.DomUtil.create('div', 'legend-box');
      div.style.cssText = 'background:rgba(255,255,255,0.94);padding:8px 10px;font-size:12px;line-height:1.7;border-radius:6px;border:1px solid #cbd5e1;box-shadow:0 2px 8px rgba(15,23,42,0.12)';
      div.innerHTML = '<b>图例</b><br>' +
        '<span class="legend-swatch" style="background:#f59e0b;border:1px solid #92400e"></span>公园<br>' +
        '<span class="legend-swatch" style="background:#ef4444;border-radius:50%"></span>医院<br>' +
        '<span class="legend-swatch" style="background:#1d4ed8"></span>主要道路（primary/trunk）<br>' +
        '<span class="legend-swatch" style="background:#64748b"></span>其他主要道路';
      return div;
    }
  });
  new Legend().addTo(map);

  // GeoServer WMS 叠加：预演可选，默认关闭；失败只记录状态，不影响本地图层
  var wmsLayer = null;
  var wmsToggle = document.getElementById('toggle-geoserver');
  function geoserverWmsUrl() {
    var qs = window.location.search || '';
    var m = qs.match(/[?&]wms=([^&]+)/);
    return decodeURIComponent(m ? m[1] : 'http://localhost:8080/geoserver/chengdu/wms');
  }
  if (wmsToggle) {
    wmsToggle.addEventListener('change', function () {
      if (wmsToggle.checked) {
        try {
          wmsLayer = L.tileLayer.wms(geoserverWmsUrl(), {
            layers: 'chengdu:parks', styles: '', format: 'image/png', transparent: true, version: '1.3.0',
            attribution: 'GeoServer（预演环境）'
          });
          wmsLayer.on('tileerror', function () { appState.wms = 'error'; setStatus(); });
          wmsLayer.addTo(map);
          appState.wms = 'requested';
        } catch (err) {
          appState.wms = 'error';
          appState.errors.push('WMS: ' + err.message);
        }
      } else if (wmsLayer) {
        map.removeLayer(wmsLayer);
        wmsLayer = null;
        appState.wms = 'off';
      }
      setStatus();
    });
  }

  window.__LAYERS = { parks: parksLayer, hospitals: hospitalsLayer, roads: roadsLayer, osm: osm, blank: blank, map: map };
  // 可选的浏览器内自检（?selftest=1）：检查图层开关、弹窗绑定与计数，结果写入 #status[data-selftest]。
  // 仅用于本示例 run.py 的回归验证，不改变正常交互逻辑。
  if (/[?&]selftest=1/.test(window.location.search)) {
    var startSelftest = function () {
      var result = { ok: false, checks: {}, errors: appState.errors.slice() };
      try {
        var counts = { parks: appState.parks, hospitals: appState.hospitals, roads: appState.roads };
        result.checks.loaded = counts.parks === 352 && counts.hospitals === 129 && counts.roads === 2081;
        // 图层开关：移除再恢复
        map.removeLayer(parksLayer);
        var off = !map.hasLayer(parksLayer);
        parksLayer.addTo(map);
        var on = map.hasLayer(parksLayer);
        result.checks.toggleParkLayer = off && on;
        map.removeLayer(hospitalsLayer); hospitalsLayer.addTo(map);
        map.removeLayer(roadsLayer); roadsLayer.addTo(map);
        result.checks.toggleAllLayers = map.hasLayer(parksLayer) && map.hasLayer(hospitalsLayer) && map.hasLayer(roadsLayer);
        // 弹窗绑定：逐层遍历，确认每个 feature 都有 popup 且非空
        function checkPopups(group) {
          var n = 0, withPopup = 0;
          group.eachLayer(function (child) {
            if (typeof child.eachLayer === 'function') {
              child.eachLayer(function (feat) { n += 1; if (feat.getPopup && feat.getPopup() && feat.getPopup().getContent()) withPopup += 1; });
            }
          });
          return n > 0 && n === withPopup;
        }
        result.checks.popups = checkPopups(parksLayer) && checkPopups(hospitalsLayer) && checkPopups(roadsLayer);
        // 真实弹窗文案：取一个有名称的公园与一个急诊医院、一个未命名要素
        var sample = {};
        parksLayer.eachLayer(function (child) {
          if (typeof child.eachLayer === 'function' && !sample.park) {
            child.eachLayer(function (feat) { if (feat.feature && feat.feature.properties && feat.feature.properties.name === '凤凰山公园') sample.park = feat.getPopup().getContent(); });
          }
        });
        hospitalsLayer.eachLayer(function (child) {
          if (typeof child.eachLayer === 'function' && !sample.hospital) {
            child.eachLayer(function (feat) { if (feat.feature && feat.feature.properties && feat.feature.properties.emergency === 'yes') sample.hospital = feat.getPopup().getContent(); });
          }
        });
        result.checks.parkPopup = !!(sample.park && sample.park.indexOf('凤凰山公园') >= 0 && sample.park.indexOf('150.3 公顷') >= 0);
        result.checks.hospitalPopup = !!(sample.hospital && sample.hospital.indexOf('有急诊') >= 0);
        // 图层控件存在且含三个矢量层名称
        var ctrl = document.querySelector('.leaflet-control-layers');
        result.checks.layerControl = !!ctrl && ctrl.textContent.indexOf('公园') >= 0 && ctrl.textContent.indexOf('医院') >= 0 && ctrl.textContent.indexOf('主要道路') >= 0;
        // 页脚许可与图例
        var footer = document.querySelector('footer');
        result.checks.attribution = !!footer && footer.textContent.indexOf('OpenStreetMap') >= 0 && footer.textContent.indexOf('ODbL 1.0') >= 0;
        result.checks.legend = !!document.querySelector('.legend-box') && document.querySelector('.legend-box').textContent.indexOf('图例') >= 0;
        // 无底图/有底图状态
        result.checks.basemapLayer = map.hasLayer(osm) || map.hasLayer(blank);
        result.checks.noErrors = appState.errors.length === 0;
        result.ok = Object.keys(result.checks).every(function (k) { return result.checks[k] === true; });
      } catch (err) {
        result.exception = String(err);
      }
      statusEl.setAttribute('data-selftest', JSON.stringify(result));
      return result;
    };
    // 等待三个 fetch 都完成（最多 8 秒）
    var waited = 0;
    var timer = setInterval(function () {
      waited += 250;
      if ((appState.parks !== null && appState.hospitals !== null && appState.roads !== null) || appState.errors.length || waited >= 8000) {
        clearInterval(timer);
        window.__SELFTEST = startSelftest();
      }
    }, 250);
  }
})();
