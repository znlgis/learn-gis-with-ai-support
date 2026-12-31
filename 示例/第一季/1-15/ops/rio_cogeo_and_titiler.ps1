# 1-15 外部工具预演脚本（环境前提，未在本机实跑）
# 本机预检：rio CLI、uvicorn、docker 均不可用（见 outputs/external_preflight.json）。
# 在装有 rio-cogeo / TiTiler / Docker 的环境执行前，请先确认命令可用，并把本脚本当作预演清单。
$ErrorActionPreference = 'Stop'
Write-Host '== 1-15 rio-cogeo / TiTiler 预演 =='

# 0. 环境预检（本机预期失败：命令不存在）
$hasRio = $null -ne (Get-Command rio -ErrorAction SilentlyContinue)
$hasUvicorn = $null -ne (Get-Command uvicorn -ErrorAction SilentlyContinue)
$hasDocker = $null -ne (Get-Command docker -ErrorAction SilentlyContinue)
Write-Host "rio=$hasRio uvicorn=$hasUvicorn docker=$hasDocker"
if (-not ($hasRio -or $hasUvicorn -or $hasDocker)) {
    Write-Host '本机无 rio/uvicorn/docker：以下命令仅作预演，不声称已执行。'
    exit 0
}

# 1. rio-cogeo：生成并校验 COG（需 pip install rio-cogeo；依赖 rasterio）
if ($hasRio) {
    rio cogeo create 数据/03_遥感影像/s2_S2A_20230903_B08.tif 示例/第一季/1-15/outputs/b08_rio_cog.tif
    rio cogeo validate 示例/第一季/1-15/outputs/b08_rio_cog.tif
    gdalinfo 示例/第一季/1-15/outputs/b08_rio_cog.tif | Select-String -Pattern 'LAYOUT|Overviews|Block'
} else {
    Write-Host '[跳过] rio 未安装；本示例已用 GDAL COG driver 生成并校验 outputs/b08_cog.tif。'
}

# 2. TiTiler：本地起服务后按 bbox/bands 请求 COG 瓦片或裁剪（需独立环境与依赖）
if ($hasUvicorn) {
    # 新终端启动：uvicorn titiler.application.main:app --host 127.0.0.1 --port 8000
    # 或将 b08_cog.tif 放到可访问的 HTTP 服务后请求：
    #   /cog/info?url=http://127.0.0.1:8000/b08_cog.tif
    #   /cog/tiles/WebMercatorQuad/{z}/{x}/{y}?url=...&bidx=1
    #   /cog/crop/{minx},{miny},{maxx},{maxy}.png?url=...&bidx=1
    Write-Host '[预演] 启动 TiTiler：uvicorn titiler.application.main:app --port 8000'
} else {
    Write-Host '[跳过] uvicorn/TiTiler 未安装；本示例已用本地 HTTP Range 服务 + GDAL /vsicurl/ 做等价演示。'
}

# 3. Docker 方式（需 docker 与网络拉取镜像；本机未安装 Docker）
if ($hasDocker) {
    Write-Host '[预演] docker compose -f 示例/第一季/1-15/config/titiler_compose.yml up -d'
} else {
    Write-Host '[跳过] Docker 不可用。'
}
