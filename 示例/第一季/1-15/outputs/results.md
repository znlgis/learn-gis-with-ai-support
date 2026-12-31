# 1-15 COG + STAC 实测结果

## 步骤 1 课程堆栈 COG 检查

- 驱动 GTiff；尺寸 1640×1290；LAYOUT=COG；COMPRESSION=DEFLATE；Block=[512, 512]；Overviews=[[820, 645], [410, 322]]；EPSG:32648；25,138,337 B
- 波段：B02_blue,B03_green,B04_red,B08_nir,B11_swir16,B12_swir22

## 步骤 2 由 B08 生成 COG

- outputs/b08_cog.tif：4,439,950 B（源 4,439,642 B）；LAYOUT=COG；COMPRESSION=DEFLATE；PREDICTOR=2；Block=[512, 512]；Overviews=[[820, 645], [410, 322]]
- 与源逐像元一致：True；min/max/valid_mean = 47/16776/2551.894（DN）

## 步骤 3 只读窗口与本地 Range 等价验证

- 窗口 [700,500,200,200]（B08）：形状 [200, 200]；min 390；max 6047；非零均值 2186.1 DN
- 整景 B08：min 47；max 16776；有效均值 2551.9 DN ≈ 0.2552 反射率
- 本地 HTTP Range 等价验证：{'success': True, 'note': '本机自建 HTTP Range 服务 + GDAL /vsicurl/，等价演示“只取需要的字节范围”；不是云端部署，也不依赖外网', 'range_probe': {'status': 206, 'bytes': 1024, 'content_range': 'bytes 0-1023/4439950'}, 'vsicurl_size': [1640, 1290], 'vsicurl_window_shape': [200, 200], 'vsicurl_window_min': 390, 'vsicurl_window_max': 6047, 'vsicurl_window_mean': 2186.1, 'server_stats': {'requests': 5, 'range_requests': 4, 'bytes_sent': 848809, 'status_206': 4}}

## 步骤 4 STAC 检索

- 端点：https://earth-search.aws.element84.com/v1/search（POST）；来源：live；HTTP 200，实时检索成功
- 请求：{"collections": ["sentinel-2-l2a"], "bbox": [103.88, 30.61, 104.05, 30.725], "datetime": "2023-09-01T00:00:00Z/2023-09-05T00:00:00Z", "limit": 3}

| id | datetime | eo:cloud_cover | 资产数 | bbox |
|---|---|---:|---:|---|
| S2A_48RUU_20230903_1_L2A | 2023-09-03T03:49:52.616000Z | 0.87074 | 35 | [103.55456310731739, 30.36678735106932, 104.06131708680557, 30.72964115316273] |
| S2A_48RVU_20230903_1_L2A | 2023-09-03T03:49:51.326000Z | 27.336818 | 35 | [103.95507166144824, 30.168707349478716, 105.10194188171681, 30.733020973424] |
| S2A_48RUV_20230903_0_L2A | 2023-09-03T03:49:44.840000Z | 5.943634 | 35 | [103.60340266099786, 30.637325921643544, 104.05867558354932, 31.631995105161806] |

## 步骤 5 最小 STAC Item

- id=s2_l2a_20230903_chengdu_stack；bbox=[103.878673, 30.608605, 104.051083, 30.726355]（west,south,east,north）；覆盖成都 AOI：True；datetime=2023-09-03T03:49:52.616000Z；proj:epsg=32648；许可=Copernicus Sentinel Data Licence
- assets：b08_cog → b08_cog.tif（存在）；stack → ../../../../数据/03_遥感影像/s2_l2a_20230903_stack.tif（存在）；hrefs_exist=True

## 步骤 6 外部工具预检（环境前提，未在本机实跑）

- rio CLI：False；uvicorn CLI：False；docker CLI：False；Python 模块：{'rio_cogeo': False, 'titiler': False, 'pystac': False, 'pystac_client': False, 'rasterio': False, 'uvicorn': False}
- 预演配置：ops/rio_cogeo_and_titiler.ps1、config/titiler_compose.yml；本地等价：GDAL COG driver + 本地 HTTP Range 服务 + /vsicurl/

## 步骤 7 Landsat STAC Item 核对

- id=LC09_L2SP_130039_20230415_02_T1；collection=landsat-c2-l2；datetime=2023-04-15T03:39:24.760483Z；bbox=[101.75010573, 29.21308475, 104.21079764, 31.38195525]
- stac_version=1.0.0；stac_extensions=7；links=5；assets=25（含 qa/ang/red/blue/green/drad/emis/emsd/trad/urad/atran/cdist/nir08/lwir11/swir16/swir22）
- 整景 bbox 判断：True（不是成都小 AOI）
- 与最小 Item 的差异见 outputs/landsat_item_check.json.comparison.differences
