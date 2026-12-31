# 步骤 4 预演：接入 GeoServer WMS/WFS（未在本机实跑）

> 依赖 1-11 发布的 `chengdu:parks` / `chengdu:roads_major`；本机无 GeoServer，以下代码未被 `run.py` 自动执行。

## WMS 瓦片图层

页面已内置“GeoServer WMS 叠加（预演环境，默认关闭）”勾选框，默认地址 `http://localhost:8080/geoserver/chengdu/wms`，也可用 URL 参数覆盖：

`http://localhost:8000/index.html?basemap=1&wms=http%3A%2F%2Flocalhost%3A8080%2Fgeoserver%2Fchengdu%2Fwms`

核心代码（`site/app.js`）：

```javascript
L.tileLayer.wms('http://localhost:8080/geoserver/chengdu/wms', {
  layers: 'chengdu:parks', styles: '', format: 'image/png', transparent: true, version: '1.3.0'
}).addTo(map);
```

注意：1-11 若要显示橙色公园，需要先在 GeoServer 给 parks 绑定 `parks_sld`，或者此处加 `styles: 'parks_sld'`；否则使用默认样式。

## WFS 作为 GeoJSON 读取

```javascript
fetch('http://localhost:8080/geoserver/chengdu/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=chengdu:parks&outputFormat=application/json&srsName=EPSG:4326')
  .then(r => r.json()).then(d => L.geoJSON(d).addTo(map));
```

若被浏览器 CORS 拦截，控制台会出现 `Access-Control-Allow-Origin` 相关错误：在 GeoServer 配置 CORS 或用同源反向代理，或改走同目录的静态 GeoJSON（本示例默认路径）。

## 预演验收清单

- [ ] 勾选 WMS 后 Network 出现 `GetMap` 请求且返回 PNG；
- [ ] WMS 公园范围与本地 `data/parks.geojson` 的 352 个要素范围一致；
- [ ] 取消勾选后 WMS 图层移除，本地三图层仍正常；
- [ ] 记录一次真实失败（如服务未启动 / 图层名未带 workspace / CORS）及修复过程。

## 降级

- 默认不勾选 WMS，本示例在无 GeoServer 时仍能完整演示；不要用离线截图冒充 WMS 已接通。
