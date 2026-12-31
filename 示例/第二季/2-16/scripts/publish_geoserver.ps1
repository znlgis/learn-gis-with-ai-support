#requires -Version 5.1
<#
.SYNOPSIS
  GeoServer 3.0.2 REST 发布预演脚本（环境前提：本机未安装 Docker/GeoServer，未在本机实跑）。
.DESCRIPTION
  依次执行：版本探测 → 建 workspace gis2 → 上传 roads.zip 与 earthquakes 临时 Shapefile zip →
  上传 quakes.sld/roads.sld 并绑定默认样式 → 回读图层 → GWC seed 小范围预热 → 写报告。
  凭据只从环境变量读取（GS_URL / GS_USER / GS_PASS），不写入仓库，不在日志中打印密码。
.EXAMPLE
  $env:GS_URL = 'http://127.0.0.1:8080/geoserver'
  $env:GS_USER = 'admin'
  $env:GS_PASS = '<从密钥管理读取>'
  pwsh -File 示例/第二季/2-16/scripts/publish_geoserver.ps1 -ReportPath 示例/第二季/2-16/outputs/geoserver_publish_report.json
#>
param(
    [string]$BaseUrl = $(if ($env:GS_URL) { $env:GS_URL } else { 'http://127.0.0.1:8080/geoserver' }),
    [string]$UserName = $(if ($env:GS_USER) { $env:GS_USER } else { 'admin' }),
    [string]$Password = $env:GS_PASS,
    [string]$ReportPath = ''
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Password)) {
    throw 'GS_PASS 环境变量未设置。请通过密钥管理/交互式输入提供强密码，不要写入脚本或仓库。'
}

$EpisodeRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RepoRoot = (Resolve-Path (Join-Path $EpisodeRoot '..\..\..')).Path
$ConfigDir = Join-Path $EpisodeRoot 'config'
$PublishDir = Join-Path $EpisodeRoot 'publish'
$BaseUrl = $BaseUrl.TrimEnd('/')
$Auth = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($UserName + ':' + $Password)))
$Headers = @{ Authorization = ('Basic ' + $Auth) }
$script:Results = @()

function Invoke-Gs {
    param([string]$Method, [string]$Path, [string]$BodyFile = '', [string]$ContentType = '', [int[]]$Allow = @(200, 201, 204))
    $uri = $BaseUrl + $Path
    $params = @{ Method = $Method; Uri = $uri; Headers = $Headers; UseBasicParsing = $true }
    if ($BodyFile) {
        $params['InFile'] = $BodyFile
        $params['ContentType'] = $ContentType
    }
    try {
        $resp = Invoke-WebRequest @params
        $code = [int]$resp.StatusCode
        $content = if ($resp.Content -is [byte[]]) { [Text.Encoding]::UTF8.GetString($resp.Content) } else { [string]$resp.Content }
    } catch {
        $r = $_.Exception.Response
        if ($r) {
            $code = [int]$r.StatusCode
            $content = ''
        } else {
            throw
        }
    }
    $ok = $Allow -contains $code
    $script:Results += [pscustomobject]@{ method = $Method; path = $Path; status = $code; expected = ($Allow -join '/'); ok = $ok }
    Write-Host ('[{0}] {1} {2} -> {3}' -f $(if ($ok) { 'OK' } else { 'FAIL' }), $Method, $Path, $code)
    if (-not $ok) { throw ('GeoServer 返回非预期状态 {0}：{1} {2}' -f $code, $Method, $Path) }
    return [pscustomobject]@{ status = $code; content = $content }
}

function Build-Zip {
    param([string]$Layer, [string]$OutZip)
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('gis2_2_16_' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $gpkg = Join-Path $RepoRoot '数据\02_城市OSM\chengdu_osm.gpkg'
    if ($Layer -eq 'earthquakes') { $gpkg = Join-Path $RepoRoot '数据\11_地震事件\usgs_earthquakes_2015_2024_m45.gpkg' }
    & ogr2ogr -f 'ESRI Shapefile' (Join-Path $tmp ($Layer + '.shp')) $gpkg $Layer -lco ENCODING=UTF-8
    if ($LASTEXITCODE -ne 0) { throw ('ogr2ogr 导出失败：' + $Layer) }
    Compress-Archive -Path (Join-Path $tmp ($Layer + '.*')) -DestinationPath $OutZip -Force
    Remove-Item -Recurse -Force $tmp
}

$roadsZip = Join-Path $PublishDir 'roads.zip'
if (-not (Test-Path $roadsZip)) { throw ('缺少发布包：' + $roadsZip + '。请先运行 python 示例/第二季/2-16/run.py 生成。') }
$quakesZip = Join-Path $PublishDir 'earthquakes.zip'
if (-not (Test-Path $quakesZip)) {
    Write-Host '[INFO] 未发现 publish/earthquakes.zip，按课程数据临时生成（仅发布时使用，不写入仓库）。'
    Build-Zip -Layer 'earthquakes' -OutZip $quakesZip
}

# 1) 版本探测
$ver = Invoke-Gs -Method GET -Path '/rest/about/version.json'
Write-Host ('  GeoServer 版本信息：' + $ver.content.Substring(0, [Math]::Min(160, $ver.content.Length)))

# 2) 建 workspace（409 视为已存在）
Invoke-Gs -Method POST -Path '/rest/workspaces' -BodyFile (Join-Path $ConfigDir 'rest\workspace.json') -ContentType 'application/json' -Allow @(200, 201, 409) | Out-Null

# 3) 上传 Shapefile zip（自动建 store + featuretype）
Invoke-Gs -Method PUT -Path '/rest/workspaces/gis2/datastores/roads/file.shp' -BodyFile $roadsZip -ContentType 'application/zip' -Allow @(200, 201) | Out-Null
Invoke-Gs -Method PUT -Path '/rest/workspaces/gis2/datastores/earthquakes/file.shp' -BodyFile $quakesZip -ContentType 'application/zip' -Allow @(200, 201) | Out-Null

# 4) 上传样式并绑定默认样式
Invoke-Gs -Method POST -Path '/rest/workspaces/gis2/styles' -BodyFile (Join-Path $ConfigDir 'rest\style_roads.json') -ContentType 'application/json' -Allow @(200, 201, 409) | Out-Null
Invoke-Gs -Method POST -Path '/rest/workspaces/gis2/styles' -BodyFile (Join-Path $ConfigDir 'rest\style_quakes.json') -ContentType 'application/json' -Allow @(200, 201, 409) | Out-Null
Invoke-Gs -Method PUT -Path '/rest/workspaces/gis2/styles/roads' -BodyFile (Join-Path $ConfigDir 'roads.sld') -ContentType 'application/vnd.ogc.sld+xml' -Allow @(200, 201) | Out-Null
Invoke-Gs -Method PUT -Path '/rest/workspaces/gis2/styles/quakes' -BodyFile (Join-Path $ConfigDir 'quakes.sld') -ContentType 'application/vnd.ogc.sld+xml' -Allow @(200, 201) | Out-Null
Invoke-Gs -Method PUT -Path '/rest/layers/gis2:roads' -BodyFile (Join-Path $ConfigDir 'rest\bind_roads.json') -ContentType 'application/json' -Allow @(200, 201) | Out-Null
Invoke-Gs -Method PUT -Path '/rest/layers/gis2:earthquakes' -BodyFile (Join-Path $ConfigDir 'rest\bind_quakes.json') -ContentType 'application/json' -Allow @(200, 201) | Out-Null

# 5) 回读图层
$readRoads = Invoke-Gs -Method GET -Path '/rest/layers/gis2:roads.json'
$readQuakes = Invoke-Gs -Method GET -Path '/rest/layers/gis2:earthquakes.json'

# 6) GWC seed 小范围预热（zoom 10-12，仅 roads）
Invoke-Gs -Method POST -Path '/gwc/rest/seed/gis2:roads.json' -BodyFile (Join-Path $ConfigDir 'rest\gwc_seed_roads.json') -ContentType 'application/json' -Allow @(200, 201, 202) | Out-Null

# 7) 输出报告（不记录密码）
$report = [ordered]@{
    executed = $true
    timestamp_utc = (Get-Date).ToUniversalTime().ToString('o')
    base_url = $BaseUrl
    version_json_excerpt = $ver.content.Substring(0, [Math]::Min(300, $ver.content.Length))
    layers = @('gis2:roads', 'gis2:earthquakes')
    readback_roads = $readRoads.content.Substring(0, [Math]::Min(600, $readRoads.content.Length))
    readback_earthquakes = $readQuakes.content.Substring(0, [Math]::Min(600, $readQuakes.content.Length))
    requests = $script:Results
}
if ($ReportPath) {
    $dir = Split-Path -Parent $ReportPath
    if ($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $report | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 -Path $ReportPath
    Write-Host ('[DONE] 发布完成，报告写入：' + $ReportPath)
} else {
    $report | ConvertTo-Json -Depth 8
}
