# 1-11 预演环境验证命令（未在本机实跑；需先启动 ops/docker-compose.yml 中的 GeoServer）
# 用法：在仓库根执行 powershell -File 示例/第一季/1-11/ops/verify_requests.ps1
$ErrorActionPreference = 'Stop'
$base = $env:GEOSERVER_URL; if (-not $base) { $base = 'http://localhost:8080/geoserver' }
$out = '示例/第一季/1-11/outputs'
New-Item -ItemType Directory -Force -Path $out | Out-Null

# WMS GetMap：BBOX 轴序 minLat,minLon,maxLat,maxLon（WMS 1.3.0 + EPSG:4326）
curl.exe -s -o "$out/parks.png" "$base/chengdu/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=chengdu:parks&STYLES=&CRS=EPSG:4326&BBOX=30.59,103.97,30.76,104.14&WIDTH=800&HEIGHT=600&FORMAT=image/png"
Write-Output "parks.png bytes=$((Get-Item "$out/parks.png").Length)"

# Capabilities
curl.exe -s -o "$out/wms_cap.xml" "$base/chengdu/wms?SERVICE=WMS&REQUEST=GetCapabilities"
curl.exe -s -o "$out/wfs_cap.xml" "$base/chengdu/wfs?SERVICE=WFS&REQUEST=GetCapabilities"
Write-Output "wms_cap hits=$((Select-String -Path "$out/wms_cap.xml" -Pattern 'chengdu:parks').Count)"
Write-Output "wfs_cap hits=$((Select-String -Path "$out/wfs_cap.xml" -Pattern 'chengdu:parks').Count)"

# WFS GetFeature
curl.exe -s -o "$out/parks_wfs.geojson" "$base/chengdu/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=chengdu:parks&outputFormat=application/json&srsName=EPSG:4326"
python -c "import json; d=json.load(open('$out/parks_wfs.geojson', encoding='utf-8')); print('features=', len(d['features']))"
