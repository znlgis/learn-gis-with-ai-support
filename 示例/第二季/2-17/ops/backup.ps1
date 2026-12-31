#requires -Version 5.1
<#
.SYNOPSIS
  2-17 静态站备份与恢复演练脚本：带时间戳 zip + SHA-256，可选解压恢复并比对哈希。
.DESCRIPTION
  环境：Windows PowerShell 5.1+ / pwsh；仅操作传入的站点与备份目录，不触碰课程原始数据。
  本脚本为作业提交的 PowerShell 版本；run.py 中的 Python 等价实现已在本机实跑并写入
  outputs/backup_restore_drill.json，二者流程一致。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File 示例/第二季/2-17/ops/backup.ps1 -SiteDir 示例/第二季/2-17/site
#>
param(
    [string]$SiteDir = (Join-Path $PSScriptRoot '..\site'),
    [string]$BackupDir = (Join-Path $PSScriptRoot 'backup'),
    [string]$RestoreDir = '',
    [string]$SourceDataDir = ''
)
$ErrorActionPreference = 'Stop'
$SiteDir = (Resolve-Path $SiteDir).Path
if (-not $RestoreDir) { $RestoreDir = Join-Path (Split-Path -Parent $BackupDir) 'restore' }
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$zipPath = Join-Path $BackupDir ("site-$stamp.zip")
# 压缩站点根目录内容（注意 \*，避免多包一层 site 目录）
Compress-Archive -Path (Join-Path $SiteDir '*') -DestinationPath $zipPath -Force
$zipHash = (Get-FileHash $zipPath -Algorithm SHA256).Hash
Set-Content -Encoding ASCII -Path ($zipPath -replace '\.zip$', '.sha256') -Value ($zipHash + '  ' + (Split-Path -Leaf $zipPath))
Write-Host ("[BACKUP] $zipPath sha256=$zipHash")

# 校验 zip 内 parks.geojson 的哈希与源文件一致（恢复前）
$tmpCheck = Join-Path ([IO.Path]::GetTempPath()) ('site217chk_' + [guid]::NewGuid().ToString('N'))
Expand-Archive -Path $zipPath -DestinationPath $tmpCheck -Force
$srcPark = Join-Path $SiteDir 'data\parks.geojson'
$zipPark = Join-Path $tmpCheck 'data\parks.geojson'
$hSite = (Get-FileHash $srcPark -Algorithm SHA256).Hash
$hBackup = (Get-FileHash $zipPark -Algorithm SHA256).Hash
Remove-Item -Recurse -Force $tmpCheck
if ($hSite -ne $hBackup) { throw '备份 zip 内 parks.geojson 哈希与站点文件不一致' }

if ($RestoreDir) {
    if (Test-Path $RestoreDir) { Remove-Item -Recurse -Force $RestoreDir }
    New-Item -ItemType Directory -Force -Path $RestoreDir | Out-Null
    Expand-Archive -Path $zipPath -DestinationPath $RestoreDir -Force
    $hRestore = (Get-FileHash (Join-Path $RestoreDir 'data\parks.geojson') -Algorithm SHA256).Hash
    if ($SourceDataDir) {
        $hSource = (Get-FileHash (Join-Path $SourceDataDir 'parks.geojson') -Algorithm SHA256).Hash
        Write-Host ("[RESTORE] restore==source => " + ($hRestore -eq $hSource) + " sha256=$hRestore")
        if ($hRestore -ne $hSource) { throw '恢复后的 parks.geojson 与课程源文件哈希不一致' }
    } else {
        Write-Host ("[RESTORE] restore==backup => " + ($hRestore -eq $hBackup) + " sha256=$hRestore")
        if ($hRestore -ne $hBackup) { throw '恢复后的 parks.geojson 与备份哈希不一致' }
    }
}
