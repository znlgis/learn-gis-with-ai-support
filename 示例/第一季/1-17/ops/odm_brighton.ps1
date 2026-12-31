# 1-17 ODM 重建预演脚本（环境前提：需 Docker + OpenDroneMap；本机未安装，未实跑）
# 说明：18 张 Brighton Beach 教学子集无 GCP/RTK、无相机内参，不保证空三成功；
#       本脚本只做环境检查与命令预演，不声称已生成正射/DSM。成片录制前须在有 Docker 的环境预演并录屏。
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$dataset = Join-Path $repoRoot '数据\06_点云与无人机'
$images = Join-Path $dataset 'images'

Write-Host '== 1-17 / 1-18 ODM 预演 =='
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "[环境前提未满足] 本机未安装 Docker，无法运行 ODM；以下命令仅作预演，不执行。"
    Write-Host 'docker run --rm -v "<abs>/数据/06_点云与无人机:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4'
    exit 0
}
docker --version
$jpg = @(Get-ChildItem $images -File | Where-Object { $_.Extension -match '^\.(jpg|jpeg)$' })
Write-Host "images=$($jpg.Count)（需为 18 张连续子集）"
if ($jpg.Count -ne 18) { throw 'images/ 下应为 18 张 JPG；请先核对数据目录' }
$src = (Resolve-Path $dataset).Path
# ODM 要求 --project-path 指向项目根，其下数据集目录（brighton）直接包含 images/；
# 本数据目录已含 images/，因此把数据目录挂到 /datasets/brighton，位置参数为 brighton。
docker run --rm -v "${src}:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4
Write-Host '若成功：输出位于数据目录下 odm_orthophoto/、odm_dem/、odm_georeferencing/ 等；若失败：先读日志，并按 outputs/odm_plan.json 的降级顺序处理。'
