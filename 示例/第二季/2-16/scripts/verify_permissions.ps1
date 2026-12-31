#requires -Version 5.1
<#
.SYNOPSIS
  GeoServer 权限边界验证脚本（环境前提：需已启动 GeoServer 3.0.2 并配置数据访问规则；本机未实跑）。
.DESCRIPTION
  预期边界：
  - 匿名 WFS GetFeature（读）→ 200
  - 匿名 WFS-T Transaction（写）→ 401/403
  - viewer 角色 WFS-T 写 → 403（Data Access Rules: gis2.roads.r=*、gis2.roads.w=ROLE_ADMIN）
  - admin 写 → 允许（返回 200；本脚本不执行真实删改，仅用不存在的 fid 探测）
  凭据只从环境变量读取：GS_URL / GS_USER / GS_PASS / GS_VIEWER_USER / GS_VIEWER_PASS。
#>
param(
    [string]$BaseUrl = $(if ($env:GS_URL) { $env:GS_URL } else { 'http://127.0.0.1:8080/geoserver' }),
    [string]$AdminUser = $(if ($env:GS_USER) { $env:GS_USER } else { 'admin' }),
    [string]$AdminPass = $env:GS_PASS,
    [string]$ViewerUser = $env:GS_VIEWER_USER,
    [string]$ViewerPass = $env:GS_VIEWER_PASS,
    [string]$ReportPath = ''
)
$ErrorActionPreference = 'Stop'
$BaseUrl = $BaseUrl.TrimEnd('/')
$Results = @()

function Try-Request {
    param([string]$Label, [string]$Method, [string]$Url, [string]$UserName = '', [string]$Password = '', [string]$Body = '', [string]$ContentType = '')
    $headers = @{}
    if ($UserName) {
        $token = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($UserName + ':' + $Password)))
        $headers['Authorization'] = 'Basic ' + $token
    }
    $params = @{ Method = $Method; Uri = $Url; Headers = $headers; UseBasicParsing = $true }
    if ($Body) { $params['Body'] = $Body; $params['ContentType'] = $ContentType }
    try {
        $resp = Invoke-WebRequest @params
        $code = [int]$resp.StatusCode
    } catch {
        $r = $_.Exception.Response
        $code = if ($r) { [int]$r.StatusCode } else { 0 }
    }
    $script:Results += [pscustomobject]@{ check = $Label; method = $Method; url = $Url; status = $code }
    Write-Host ('[{0}] {1} -> HTTP {2}' -f $Label, $Method, $code)
    return $code
}

if ([string]::IsNullOrWhiteSpace($AdminPass)) { throw 'GS_PASS 环境变量未设置。' }
$wfsRead = $BaseUrl + '/gis2/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=gis2:roads&outputFormat=application/json&count=1'
$wmtsMvt = $BaseUrl + '/gwc/service/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=gis2:roads&STYLE=&TILEMATRIXSET=EPSG:900913&TILEMATRIX=EPSG:900913:12&TILEROW=1679&TILECOL=3231&FORMAT=application/vnd.mapbox-vector-tile'
$wfsT = @'
<wfs:Transaction service="WFS" version="1.0.0" xmlns:wfs="http://www.opengis.net/wfs" xmlns:ogc="http://www.opengis.net/ogc">
  <wfs:Update typeName="gis2:roads">
    <wfs:Property><wfs:Name>name</wfs:Name><wfs:Value>__permission_probe__</wfs:Value></wfs:Property>
    <ogc:Filter><ogc:FeatureId fid="gis2.roads.__nonexistent__"/></ogc:Filter>
  </wfs:Update>
</wfs:Transaction>
'@
$wfsTUrl = $BaseUrl + '/gis2/ows?service=WFS&version=1.0.0&request=Transaction'

$anonRead = Try-Request -Label 'anonymous_read_wfs' -Method GET -Url $wfsRead
$anonWrite = Try-Request -Label 'anonymous_write_wfst' -Method POST -Url $wfsTUrl -Body $wfsT -ContentType 'text/xml'
$anonWmts = Try-Request -Label 'anonymous_read_wmts_mvt' -Method GET -Url $wmtsMvt
$adminWrite = Try-Request -Label 'admin_write_wfst_probe' -Method POST -Url $wfsTUrl -UserName $AdminUser -Password $AdminPass -Body $wfsT -ContentType 'text/xml'
$viewerWrite = $null
if ($ViewerUser -and $ViewerPass) {
    $viewerWrite = Try-Request -Label 'viewer_write_wfst' -Method POST -Url $wfsTUrl -UserName $ViewerUser -Password $ViewerPass -Body $wfsT -ContentType 'text/xml'
}

$summary = [ordered]@{
    executed = $true
    timestamp_utc = (Get-Date).ToUniversalTime().ToString('o')
    base_url = $BaseUrl
    expectations = @{
        anonymous_read_wfs = '200'
        anonymous_write_wfst = '401 or 403'
        anonymous_read_wmts_mvt = '200 (if MVT/WMTS enabled)'
        admin_write_wfst_probe = '200 (allowed; non-existent fid is a no-op)'
        viewer_write_wfst = '403 (if viewer account provided)'
    }
    results = $Results
}
$summary | ConvertTo-Json -Depth 8 | Write-Host
if ($ReportPath) {
    $dir = Split-Path -Parent $ReportPath
    if ($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $summary | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 -Path $ReportPath
}
