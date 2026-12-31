# 1-18 ODM 最小命令预演脚本（环境前提：需 Docker + OpenDroneMap；本机未安装，未实跑）
# 本脚本只做环境预检并打印命令，不执行重建，不声称已生成正射/DSM。
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$dataset = Join-Path $repoRoot '数据\06_点云与无人机'
$images = Join-Path $dataset 'images'
Write-Host '== 1-18 ODM 最小命令预演 =='
$jpg = @(Get-ChildItem $images -File | Where-Object { $_.Extension -match '^\.(jpg|jpeg)$' })
Write-Host "images=$($jpg.Count)（应为 18 张连续子集）"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host '[环境前提未满足] Docker 未安装：以下命令只作预演，不执行，不声称已生成正射/DSM。'
    Write-Host 'docker run --rm -v "<abs>/数据/06_点云与无人机:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4'
    Write-Host '18 张连续子集、无 GCP/RTK：不保证空三成功；若失败先核对覆盖/重叠，再降低 pc-quality/feature-quality。'
    exit 0
}
docker --version
$src = (Resolve-Path $dataset).Path
if ($jpg.Count -ne 18) { throw 'images/ 下应为 18 张 JPG' }
# 目录前提：--project-path /datasets，位置参数 brighton 是数据集名；/datasets/brighton/images/ 即本地 images/
docker run --rm -v "${src}:/datasets/brighton" opendronemap/odm:latest --project-path /datasets brighton --orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4
