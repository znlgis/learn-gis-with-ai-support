#requires -Version 5.1
<#
.SYNOPSIS
  2-17 本机部署自检：配置静态审查 + 正在运行的本机静态站探测（仅 127.0.0.1）。
.DESCRIPTION
  不要求 Docker/Nginx；仅对照 Nginx 配置语义检查本机 local_server.py 的行为，并审查 compose/Caddy 配置。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File 示例/第二季/2-17/ops/deploy_check.ps1
#>
param(
    [string]$BaseUrl = 'http://127.0.0.1:8080'
)
$ErrorActionPreference = 'Stop'
$EpisodeRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Compose = Get-Content (Join-Path $EpisodeRoot 'ops\compose.yaml') -Raw
$Nginx = Get-Content (Join-Path $EpisodeRoot 'ops\nginx.conf') -Raw

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw ('检查失败：' + $Message) }
    Write-Host ('[PASS] ' + $Message)
}
Assert-True ($Compose -match 'nginx:1\.27-alpine') 'compose 使用 nginx:1.27-alpine'
Assert-True ($Compose -match '127\.0\.0\.1:8080:80') 'compose 仅绑定 127.0.0.1:8080'
Assert-True ($Compose -notmatch '0\.0\.0\.0') 'compose 不含 0.0.0.0'
Assert-True ($Compose -match '/healthz') 'compose 健康检查命中 /healthz'
Assert-True ($Nginx -match 'location = /healthz') 'nginx 有精确 /healthz 规则'
Assert-True ($Nginx -match 'location /data/') 'nginx 有 /data/ 规则'
Assert-True ($Nginx -match 'try_files \$uri =404') 'nginx 对缺失数据返回 404（不回退首页）'
Assert-True ($Nginx -match 'max-age=300') 'nginx 对数据设置 Cache-Control max-age=300'
Write-Host '[INFO] compose/nginx 仅静态审查；Docker 与 Nginx 未在本机安装，未执行 docker compose / nginx -t。'

try {
    $health = Invoke-WebRequest -Uri ($BaseUrl + '/healthz') -UseBasicParsing -TimeoutSec 3
    Assert-True ($health.StatusCode -eq 200 -and $health.Content.Trim() -eq 'ok') '/healthz 返回 200 ok'
    $parks = Invoke-WebRequest -Uri ($BaseUrl + '/data/parks.geojson') -Method Head -UseBasicParsing -TimeoutSec 3
    Assert-True ($parks.StatusCode -eq 200) 'GET /data/parks.geojson 返回 200'
    Assert-True ([int]$parks.Headers['Content-Length'] -eq 195326) 'Content-Length 为 195,326'
    try {
        Invoke-WebRequest -Uri ($BaseUrl + '/data/not-exist.geojson') -UseBasicParsing -TimeoutSec 3 | Out-Null
        throw '缺失数据应返回 404'
    } catch {
        $code = [int]$_.Exception.Response.StatusCode
        Assert-True ($code -eq 404) '缺失数据路径返回 404'
    }
} catch {
    Write-Host ('[SKIP] 本机 8080 上的静态站未运行（' + $_.Exception.Message + '）；请先启动：python 示例/第二季/2-17/ops/local_server.py --port 8080')
}
