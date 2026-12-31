# 2-20 make_tiles.ps1 —— 复现 parks MVT 与 pois MBTiles（从仓库根执行）
# 用法： powershell -ExecutionPolicy Bypass -File 示例/第二季/2-20/make_tiles.ps1
$ErrorActionPreference = 'Stop'
$ep = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Resolve-Path (Join-Path $ep '..\..\..')
Set-Location $repo
$siteTiles = Join-Path $ep 'site\tiles'
if (Test-Path $siteTiles) { Remove-Item -Recurse -Force $siteTiles }
New-Item -ItemType Directory -Force -Path $siteTiles | Out-Null
$outDir = Join-Path $ep 'outputs'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

ogr2ogr -f MVT (Join-Path $siteTiles 'parks.mvt') '数据\02_城市OSM\parks.geojson' -dsco MINZOOM=10 -dsco MAXZOOM=14 -dsco EXTENT=4096 -nln parks
ogr2ogr -f MBTiles (Join-Path $outDir 'pois.mbtiles') '数据\02_城市OSM\pois.geojson' -dsco MINZOOM=10 -dsco MAXZOOM=14 -nln pois

$pbf = Get-ChildItem (Join-Path $siteTiles 'parks.mvt') -Recurse -Filter *.pbf
Write-Host ('MVT pbf count=' + $pbf.Count + ' bytes=' + ($pbf | Measure-Object Length -Sum).Sum)
python -c "import sqlite3, os; c=sqlite3.connect(os.path.join(r'$outDir','pois.mbtiles')); print('MBTiles', c.execute('select count(*), sum(length(tile_data)), min(zoom_level), max(zoom_level) from tiles').fetchone())"
