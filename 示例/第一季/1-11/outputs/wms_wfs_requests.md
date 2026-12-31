# WMS / WFS / Capabilities 请求清单（1-11，预演环境命令，未在本机实跑）

> 以下均假设 GeoServer 在 `http://localhost:8080/geoserver`，Workspace `chengdu`。执行前请按实际端口/路径调整；本机未运行 GeoServer。

## 1. WMS GetMap（步骤 6）

```powershell
# WMS 1.3.0 + EPSG:4326：BBOX 轴序为 minLat,minLon,maxLat,maxLon
curl.exe -s -o outputs/parks.png "http://localhost:8080/geoserver/chengdu/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=chengdu:parks&STYLES=&CRS=EPSG:4326&BBOX=30.59,103.97,30.76,104.14&WIDTH=800&HEIGHT=600&FORMAT=image/png"
```

- 预期（未实测）：`outputs/parks.png` 为非空 PNG，橙色公园；若用默认样式则非橙色，需先绑定 `parks_sld` 或 `STYLES=parks_sld`。
- 失败案例（待预演实跑记录）：把 BBOX 写成 `103.97,30.59,104.14,30.76`（轴序写反），WMS 1.3.0 + EPSG:4326 下通常返回空白图或异常；记录实际返回。

## 2. Capabilities（步骤 7）

```powershell
curl.exe -s -o outputs/wms_cap.xml "http://localhost:8080/geoserver/chengdu/wms?SERVICE=WMS&REQUEST=GetCapabilities"
curl.exe -s -o outputs/wfs_cap.xml "http://localhost:8080/geoserver/chengdu/wfs?SERVICE=WFS&REQUEST=GetCapabilities"
Select-String -Path outputs/wms_cap.xml -Pattern "chengdu:parks"
Select-String -Path outputs/wfs_cap.xml -Pattern "chengdu:parks"
```

## 3. WFS GetFeature（步骤 7）

```powershell
curl.exe -s -o outputs/parks_wfs.geojson "http://localhost:8080/geoserver/chengdu/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=chengdu:parks&outputFormat=application/json&srsName=EPSG:4326"
python -c "import json; d=json.load(open('outputs/parks_wfs.geojson', encoding='utf-8')); print('features=', len(d['features']))"
```

- 预期（未实测）：`features= 352`；`roads_major` 同理应为 2081。
- 若服务不允许跨域，浏览器端 WFS 需配置 CORS 或走同源代理（与 1-12 步骤 4 呼应）。
