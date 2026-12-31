# 1-15｜COG + STAC：遥感影像的云原生打开方式

- 对应视频文案：[1-15_COG与STAC.md](../../../视频文案/第一季/1-15_COG与STAC.md)
- 演示入口：`python 示例/第一季/1-15/run.py`（仓库根执行；任意 cwd 也可）
- 本机实测状态：**已实跑通过**（GDAL 3.13.4、Python 3.12、pyproj、matplotlib；约 4–5 秒；实时 STAC 检索 HTTP 200，离线自动回退本地快照）
- 外部预演项：rio-cogeo、TiTiler / uvicorn、Docker（环境前提，未安装，未在本机实跑；仅做预检并保留预演配置）

## 这一集演示什么

以课程 Sentinel-2 L2A 6 波段堆栈为对象，完整走一遍“云原生影像”的打开链路：先用 GDAL 确认堆栈本身就是 COG（`LAYOUT=COG`、DEFLATE、512×512 块、两级概览），再把 B08 单波段按 COG 参数重写并验证布局、概览与像元值一致；接着只读一个 200×200 窗口，验证“按范围取数”的结果与整景统计的差异。随后通过 Earth Search 做一次真实的 STAC 检索（POST，3 景，含课程同景），手写一个最小 STAC Item（bbox 由堆栈真实边界反算），并核对课程提供的真实 Landsat STAC Item，比较“整景 Item”与“最小教学 Item”的字段差异。由于本机没有 rio-cogeo、TiTiler、uvicorn、Docker，本示例用**本地 HTTP Range 服务 + GDAL `/vsicurl/`** 等价演示 HTTP 206 按字节范围读取，并把外部工具的预演命令与 Compose 配置保留在 `ops/` 与 `config/` 中。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：验证课程堆栈已是 COG | `gdal.Info(format='json')` 读取驱动、尺寸、IMAGE_STRUCTURE、块、概览、EPSG；与 `core_imagery_meta.json` 对照 | GTiff，1640×1290，`LAYOUT=COG`，`COMPRESSION=DEFLATE`，Block 512×512，Overviews 820×645 / 410×322，EPSG:32648，6 波段；见 `outputs/cog_stats.json` 与 `outputs/results.md` |
| 步骤 2：从单波段生成 COG | `gdal.Translate(..., format='COG', creationOptions=['COMPRESS=DEFLATE','PREDICTOR=2','OVERVIEWS=AUTO'])` 从 B08 生成；逐像元比较与源数组一致，比较统计值 | `outputs/b08_cog.tif`：4,439,950 B（源 4,439,642 B，见边界说明），`LAYOUT=COG`、DEFLATE、PREDICTOR=2、512 块、两级概览；min/max/valid_mean = 47 / 16776 / 2551.894（DN） |
| 步骤 3：只读窗口，验证“按范围取数” | `gdal.Translate('', ds, srcWin=[700,500,200,200], bandList=[4])`；另起本地 HTTP Range 服务并用 GDAL `/vsicurl/` 读同一窗口 | 窗口 200×200，min 390、max 6047、非零均值 2186.1 DN；整景 min 47、max 16776、有效均值 2551.9 DN（≈0.2552 反射率）；本地 Range：探测 206（bytes 0-1023/4439950），/vsicurl/ 窗口结果一致；见 `outputs/cog_stats.json.range_demo` |
| 步骤 4：STAC 检索 | `urllib` POST `https://earth-search.aws.element84.com/v1/search`，请求 bbox [103.88, 30.61, 104.05, 30.725]、datetime 2023-09-01/05、collection sentinel-2-l2a、limit 3；失败时回退 `config/es_search_snapshot.json` | 实时 HTTP 200，3 景：S2A_48RUU_20230903_1_L2A（云量 0.87074）、S2A_48RVU_20230903_1_L2A（27.336818）、S2A_48RUV_20230903_0_L2A（5.943634）；原始响应 `outputs/es_search.json`，摘要 `outputs/stac_search_summary.json` |
| 步骤 5：写一个最小 STAC Item | 由堆栈 GeoTransform 四角经 EPSG:32648→4326 反算 bbox 与 Polygon 环，写 Item，校验必需字段与 assets href 真实存在 | `outputs/s2_20230903_item.json`：id `s2_l2a_20230903_chengdu_stack`，bbox [103.878673, 30.608605, 104.051083, 30.726355]（west,south,east,north），datetime 2023-09-03T03:49:52.616000Z，proj:epsg 32648，许可 Copernicus Sentinel Data Licence；assets：`b08_cog.tif` 与 `../../../../数据/03_遥感影像/s2_l2a_20230903_stack.tif`，均存在 |
| 步骤 6：rio cogeo 与 TiTiler（本机未安装，需安装/预演） | 预检 `rio`、`uvicorn`、`docker` 与 Python 模块，结果写入 JSON；生成预演脚本与 Compose；本地以 HTTP Range + /vsicurl/ 等价演示 | `outputs/external_preflight.json` 全部为 false；`ops/rio_cogeo_and_titiler.ps1`、`config/titiler_compose.yml`（未执行）；本地等价验证成功（4 次 206、传输 848,809 B 完成 200×200 窗口读取） |
| 步骤 7：用 STAC 元数据核对 Landsat 样例 | 读取 `landsat_stac_item.json`，核对 id、collection、datetime、bbox、资产与扩展，比较与本示例最小 Item 的差异 | id `LC09_L2SP_130039_20230415_02_T1`，collection `landsat-c2-l2`，datetime `2023-04-15T03:39:24.760483Z`，bbox [101.75010573, 29.21308475, 104.21079764, 31.38195525]，25 个资产、5 个 links、7 个扩展；见 `outputs/landsat_item_check.json` |

## 运行方式

```powershell
# 仓库根目录
python 示例/第一季/1-15/run.py
# 可选：最小 STAC Item 自检（pytest，不联网）
python -m pytest 示例/第一季/1-15/tests/test_stac_item.py -q
```

- 依赖：Python 3.12、GDAL 3.13+（含 COG 驱动与 /vsicurl/）、pyproj、numpy、matplotlib；可选 pytest。
- 运行时间：本机约 4–5 秒；联网时做一次 STAC POST（超时 10 秒），断网时自动读取 `config/es_search_snapshot.json` 并标记 `source=fallback_snapshot`，退出码仍为 0。
- 所有输出写入本集 `outputs/`，不修改课程原始数据；`_tmp/` 运行结束即清理。

## 实测结果

本机实跑（2026-12-30）关键数字与文案预期一致，脚本内 `du.check` 断言全部 PASS：

- 课程堆栈：GTiff 1640×1290、6 波段、EPSG:32648、25,138,337 B；`LAYOUT=COG`、`COMPRESSION=DEFLATE`、Block 512×512、Overviews 820×645 与 410×322。
- 新 COG：`outputs/b08_cog.tif` 4,439,950 B，`LAYOUT=COG`、DEFLATE、PREDICTOR=2、512 块、两级概览；与源逐像元一致（`arrays_equal_to_source=true`）；统计 min 47 / max 16776 / mean 2551.894（源文件同统计）。
- 窗口：`[700,500,200,200]`、B08：200×200，min 390、max 6047、非零均值 2186.1 DN；整景 min 47、max 16776、有效均值 2551.9 DN ≈ 0.2552 反射率。
- 本地 Range 等价验证：`Range: bytes=0-1023` 返回 206、1024 B、`Content-Range: bytes 0-1023/4439950`；`/vsicurl/` 读取同一窗口得 390 / 6047 / 2186.1，与本地读取完全一致；服务端共 5 次请求（4 次 206），传输 848,809 B。
- STAC 检索：实时 HTTP 200，返回 3 景（`S2A_48RUU_20230903_1_L2A` 云量 0.87074、`S2A_48RVU_20230903_1_L2A` 27.336818、`S2A_48RUV_20230903_0_L2A` 5.943634）；首条 assets 35 个。原始响应保存在 `outputs/es_search.json`。
- 最小 Item：bbox [103.878673, 30.608605, 104.051083, 30.726355]，覆盖成都 AOI；datetime 2023-09-03T03:49:52.616000Z；proj:epsg 32648；2 个 assets href 均存在；`pytest` 4 项通过。
- Landsat 核对：id `LC09_L2SP_130039_20230415_02_T1`、collection `landsat-c2-l2`、datetime `2023-04-15T03:39:24.760483Z`、bbox [101.75010573, 29.21308475, 104.21079764, 31.38195525]；25 个资产（含 qa/ang/red/blue/green/drad/emis/emsd/trad/urad/atran/cdist/nir08/lwir11/swir16/swir22）、5 个 links、7 个 STAC 扩展。
- 与文案的差异：文案记录按步骤 2 参数重跑 COG“输出同为 4,439,642 B”；本机 GDAL 3.13.4 生成文件为 4,439,950 B（比源多 308 B），但布局、压缩、预测器、块、两级概览、像元值与统计完全一致，已在 `summary.json.cog_generated` 中如实记录，不硬凑字节数。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化实测摘要：堆栈检查、COG 统计、窗口、Range 演示、STAC 检索、最小 Item、外部预检、Landsat 核对 |
| `outputs/results.md` | 人读版实测结果（对应步骤 1–7） |
| `outputs/b08_cog.tif` | 由 B08 生成的 COG（1640×1290，UInt16，EPSG:32648，DEFLATE+PREDICTOR=2，两级概览） |
| `outputs/es_search.json` | STAC 检索原始响应（实时结果或本地快照回退，含 3 个 feature） |
| `outputs/stac_search_summary.json` | 检索请求参数、来源（live/fallback）、3 景的 id/datetime/云量/bbox/资产摘要 |
| `outputs/s2_20230903_item.json` | 最小 STAC Item（bbox、geometry、proj:epsg、许可、2 个本地可核验资产） |
| `outputs/landsat_item_check.json` | Landsat 真实 STAC Item 字段核对与最小 Item 的差异对照 |
| `outputs/external_preflight.json` | rio/uvicorn/docker 与 Python 模块可用性预检（全部 false） |
| `outputs/cog_stats.json` | 堆栈检查、COG 检查、窗口统计、本地 Range 等价演示明细 |
| `outputs/cog_stac_overview.png` | B08 反射率渲染 + 只读窗口位置；STAC 3 景 bbox vs 课程 AOI vs Landsat 整景范围对照图 |
| `outputs/../ops/rio_cogeo_and_titiler.ps1` | rio-cogeo / TiTiler / Docker 预演脚本（含环境检查，本机不执行外部步骤） |
| `outputs/../config/titiler_compose.yml` | TiTiler 服务 Compose 预演配置（环境前提，未启动） |
| `outputs/../config/es_search_snapshot.json` | STAC 检索本地兜底快照（2026-12-30 实测响应） |
| `outputs/../tests/test_stac_item.py` | 最小 Item 自检（字段、bbox 顺序、href 存在、COG 布局），pytest 4 项通过 |

## 数据、许可与边界

- `数据/03_遥感影像/s2_l2a_20230903_stack.tif`、`s2_S2A_20230903_B08.tif`：Copernicus Sentinel-2 L2A（场景 S2A_48RUU_20230903_1_L2A，2023-09-03，云量 0.87%，AOI 103.88–104.05°E、30.61–30.725°N），Copernicus Sentinel Data Licence（免费开放，需署名）；DN × 0.0001 为地表反射率，0 为 NoData。
- `数据/_staging/core_imagery_meta.json`：课程内部元数据（场景、AOI、SCL 坏像元占比 0.068 等），随数据包分发。
- `数据/08_夜间灯光与热红外/metadata/landsat_stac_item.json`：USGS/NASA Landsat Collection 2 Level-2（公有领域；STAC 元数据经 Planetary Computer 获取）；它是整景范围（约 2.46°×2.17°），不是成都小 AOI。
- 边界：① 本地 Item 的 href 是相对本地文件的路径（`b08_cog.tif` 与 `../../../../数据/...`），不是云端 URL，不能直接当在线 STAC Item 发布；② `es_search.json` 的 `license: proprietary` 是 Earth Search 占位字段，实际许可按 Copernicus Sentinel Data Licence；③ 本地 Range 服务只绑定 127.0.0.1，是等价教学演示，不代表已部署云端 COG/TiTiler，也未做公网 HTTP Range/CORS 测试；④ 堆栈 AOI 与年度 NDVI 的 AOI（103.92–104.04°E、30.62–30.71°N）不同，引用时已写清字段来源；⑤ 不修改原始数据，不下载大型底图或镜像。

## 外部环境与预演说明

- **rio-cogeo**（环境前提，未安装，未在本机实跑）：`ops/rio_cogeo_and_titiler.ps1` 给出 `rio cogeo create` / `rio cogeo validate` 预演命令；本机用 GDAL COG driver 完成等价生成与校验。
- **TiTiler / uvicorn**（环境前提，未安装，未在本机实跑）：`config/titiler_compose.yml` 提供容器化启动配置；`ops/` 脚本保留 `/cog/info`、`/cog/tiles`、`/cog/crop` 预演说明。本机以本地 HTTP Range 服务 + GDAL `/vsicurl/` 实测“只读所需字节范围”。
- **Docker**（环境前提，未安装，未在本机实跑）：未启动任何容器，未拉取镜像；Compose 文件仅作目标环境预演配置。
- 降级路径：断网时 STAC 检索读取 `config/es_search_snapshot.json`，输出 `source=fallback_snapshot`；外部工具不可用不影响 COG、窗口、Item 与 Landsat 核对全部本机实测。

## 作业与自检

- 作业要求：① 生成的 COG（或生成命令与 `gdalinfo` 验证输出）→ `outputs/b08_cog.tif` 与 `outputs/cog_stats.json`；② 最小 STAC Item JSON → `outputs/s2_20230903_item.json`；③ 真实 STAC 检索结果摘要 → `outputs/es_search.json` 与 `outputs/stac_search_summary.json`；④ 200 字以内“云原生读取链路”说明（COG → STAC → 服务）可参考本 README“这一集演示什么”与 `outputs/results.md`。
- 自检命令：

```powershell
python 示例/第一季/1-15/run.py
python -X utf8 -c "import json; d=json.load(open('示例/第一季/1-15/outputs/s2_20230903_item.json', encoding='utf-8')); print(d['bbox'], list(d['assets']))"
gdalinfo 示例/第一季/1-15/outputs/b08_cog.tif | Select-String 'LAYOUT|Overviews'
python -m pytest 示例/第一季/1-15/tests/test_stac_item.py -q
python 示例/verify_examples.py --ep 1-15
```

脚本断言覆盖：堆栈 COG 布局/尺寸/块/概览/波段、B08 新 COG 布局/概览/统计与逐像元一致、窗口 min/max/mean、整景统计、本地 Range 206 与 /vsicurl/ 窗口一致、STAC 3 景 ID 与云量、最小 Item bbox/href/proj/许可、外部模块未安装、Landsat 字段与资产；全部通过后退出码为 0。
