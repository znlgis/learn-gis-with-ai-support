# 2-05 PostGIS 预演脚本（环境前提：未在本机实跑；仅 Docker + PostgreSQL/PostGIS 预演环境使用）
# 运行前准备：
#   1) 已安装 Docker Desktop 并启动；
#   2) 在本地 shell 设置 $env:POSTGRES_PASSWORD = "<本地强密码>"（不要写进任何仓库文件）；
#   3) 在仓库根执行：pwsh -File 示例/第二季/2-05/ops/preflight.ps1
# 本脚本会：起容器 -> 等待 healthy -> 执行 setup/import/queries/verify -> 保存计划与核对输出到 ops/plan_capture/。
# 它不会把密码打印到屏幕或写入日志；如未设置密码会直接退出。
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$ep = Split-Path -Parent $here
$root = (Resolve-Path (Join-Path $ep "../../..")).Path
$cap = Join-Path $here "plan_capture"
New-Item -ItemType Directory -Force -Path $cap | Out-Null

if (-not $env:POSTGRES_PASSWORD) {
  Write-Error "未设置 POSTGRES_PASSWORD。请先在本地 shell 设置环境变量（不要写入仓库）。"
  exit 2
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Error "未找到 docker 命令。请确认预演环境已安装并启动 Docker Desktop。"
  exit 2
}

Set-Location $root
Write-Host "[1/6] 启动 PostGIS 容器（仅 127.0.0.1:5432）..."
docker compose -f (Join-Path $here "docker-compose.yml") up -d

Write-Host "[2/6] 等待容器 healthy..."
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  $status = (docker inspect --format "{{.State.Health.Status}}" pg-gis 2>$null)
  if ($status -eq "healthy") { $ok = $true; break }
  Start-Sleep -Seconds 2
}
if (-not $ok) { Write-Error "容器未在 120 秒内 healthy，请 docker logs pg-gis 排查。"; exit 1 }

Write-Host "[3/6] 建扩展（sql/01_setup.sql）..."
Get-Content -Raw -Encoding utf8 (Join-Path $ep "sql/01_setup.sql") | docker exec -i pg-gis psql -U postgres -d gis -v ON_ERROR_STOP=1 | Tee-Object -FilePath (Join-Path $cap "01_setup.log")

Write-Host "[4/6] 导入 earthquakes/roads/hospitals（无空间索引；sql/02_import.sh 等价命令）..."
$eqAbs = Join-Path $root "数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg"
$osmAbs = Join-Path $root "数据/02_城市OSM/chengdu_osm.gpkg"
# ogr2ogr 在宿主机执行（需本机有 ogr2ogr 与 psql 客户端；若无，可在容器内安装 gdal-bin 后挂载数据运行）
$env:PGPASSWORD = $env:POSTGRES_PASSWORD
ogr2ogr -f PostgreSQL "PG:host=127.0.0.1 port=5432 user=postgres dbname=gis" $eqAbs earthquakes -nln earthquakes -lco GEOMETRY_NAME=geom -lco SPATIAL_INDEX=NONE -lco FID=ogc_fid
ogr2ogr -f PostgreSQL "PG:host=127.0.0.1 port=5432 user=postgres dbname=gis" $osmAbs roads -nln roads -lco GEOMETRY_NAME=geom -lco SPATIAL_INDEX=NONE -lco FID=ogc_fid
ogr2ogr -f PostgreSQL "PG:host=127.0.0.1 port=5432 user=postgres dbname=gis" $osmAbs hospitals -nln hospitals -lco GEOMETRY_NAME=geom -lco SPATIAL_INDEX=NONE -lco FID=ogc_fid
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue

Write-Host "[5/6] 执行优化前后 EXPLAIN 与物化视图（sql/03_queries.sql），输出保存到 ops/plan_capture/..."
Get-Content -Raw -Encoding utf8 (Join-Path $ep "sql/03_queries.sql") | docker exec -i pg-gis psql -U postgres -d gis -v ON_ERROR_STOP=1 | Tee-Object -FilePath (Join-Path $cap "03_queries.log")

Write-Host "[6/6] 执行核对查询（sql/04_verify.sql）..."
Get-Content -Raw -Encoding utf8 (Join-Path $ep "sql/04_verify.sql") | docker exec -i pg-gis psql -U postgres -d gis -v ON_ERROR_STOP=1 | Tee-Object -FilePath (Join-Path $cap "04_verify.log")

Write-Host "完成：请把 plan_capture/03_queries.log 中的真实计划节点、Planning/Execution Time、Buffers 与返回行数回填 outputs/postgis_plan_preview.md。"
