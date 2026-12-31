# 1-19 SMRF 管线预演/复现脚本（PDAL 2.10 可在本机运行；run.py 已内置完整实现）
# 说明：PDAL 的 writers 对含中文的路径会报编码错误；建议在 ASCII 临时目录执行，或把点云复制到纯英文路径。
# 本脚本仅演示独立运行方式，不会删除数据；运行前请确认输出目录为纯英文路径。
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$raw = Join-Path $repoRoot '数据\06_点云与无人机\lidar_plot_raw.laz'
if (-not (Get-Command pdal -ErrorAction SilentlyContinue)) { throw 'PDAL 未安装或不在 PATH' }
pdal --version
Write-Host '实际复现请运行：python 示例/第一季/1-19/run.py（在系统临时目录执行并自动清理大 CSV）。'
Write-Host '或手动：把 lidar_plot_raw.laz 复制到纯英文目录，改写 ops/smrf_pipeline.json 的 filename 后执行：'
Write-Host '  pdal pipeline smrf_pipeline.json'
Write-Host '参数：scalar=1.25 slope=0.15 threshold=0.45 window=18 cell=1.0；输出 idw 2m radius=4 nodata=-9999'
Write-Host '注意：SMRF 仅作对照，主 DEM 用 lidar_dem.tif；地面点数与 README 的 290,073 存在实现/参数差异（本机实测 297,984）。'
