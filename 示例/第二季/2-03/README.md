# 2-03｜栅格建模：适宜性评价与多准则决策，权重一变结论还稳吗

- **对应视频文案**：[2-03_栅格建模适宜性评价.md](../../../视频文案/第二季/2-03_栅格建模适宜性评价.md)
- **演示入口**：从仓库根执行 `python 示例/第二季/2-03/run.py`（任意 cwd 亦可；本机实测约 16 秒）。
- **本机实测状态**：已验证（`verified: true`），步骤 1–6 全部实跑；`pytest` 4 项通过、无 warning；outputs 约 5.74 MB（含 4 幅压缩 GeoTIFF 约 3.0 MB 与 3 张 PNG 约 2.2 MB，超 5 MB 建议值但低于 10 MB 上限）。
- **外部预演项**：无。全部使用本机已装的 GDAL、geopandas、scipy、numpy、matplotlib、pytest，未依赖任何外部服务或未安装工具。

## 这一集演示什么

用成都主城 10 m 模板（1640×1290，EPSG:32648）做一张“公园选址教学示意”的栅格适宜性图：先核对 DEM/slope/WorldCover 同网格并复核 WorldCover 六类占比（树木 25.56%、草地 4.44%、农田 11.16%、建成区 54.91%、裸地 3.50%、水体 0.43%），再检查坡度分布（均值 2.412°，P50 2.124°、P90 4.300°）；把 OSM 道路 7,685 条与水体 160 个栅格化到同一 10 m 模板，用欧氏距离变换得到“到最近道路/水体”的距离层（米），按 4 个准则层打分（0–100），以权重 0.25/0.25/0.30/0.20 加权叠置并分 5 级。最后换两套权重——地形优先 0.50/0.15/0.20/0.15 与可达优先 0.15/0.20/0.50/0.15——比较前 10% 高适宜区的 Jaccard 重合度与全像素 Spearman 排序相关，并拆解高适宜区的 WorldCover 构成，回答“权重一变结论还稳吗”。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：输入核对与模板确认 | `run.py` 直接打开 DEM、slope、WorldCover，断言 1640×1290、EPSG:32648、10 m、三者 geoTransform 完全一致；另读 `slope_dujiangyan.tif` 做地形对照 | `outputs/input_stats.json`；DEM/slope/WorldCover 同网格，geoTransform = [392642.028, 10, 0, 3399661.190, 0, -10]；坡度 0–24.706°、均值 2.412°；都江堰对照均值 27.81°、最大 84.87° |
| 步骤 2：WorldCover 类别统计复核 | `np.unique(arr, return_counts=True)` 统计 6 类像元数与占比，逐类断言与文案一致；检查唯一值集合仅 {10,30,40,50,60,80} | `outputs/worldcover_stats.csv`；树木 540,796（25.56%）、草地 93,930（4.44%）、农田 236,036（11.16%）、建成区 1,161,647（54.91%）、裸地 74,094（3.50%）、水体 9,097（0.43%），合计 2,115,600 |
| 步骤 3：坡度分布检查 | 对 slope 数组求分位数与阈值占比，决定分段打分断点（2°/5°/8°/15°）；并核对都江堰对照 | `outputs/slope_distribution.csv`；P50 2.124°、P90 4.300°、P95 5.265°、P99 7.585°；>5° 5.94%、>8° 0.78%、>15° 0.02%、≤2° 46.19% |
| 步骤 4：距离层栅格化（道路、水体） | OSM roads（7,685）与 water（160）`to_crs(32648)` 后按模板 `gdal.Rasterize`（道路 ALL_TOUCHED、水体不 ALL_TOUCHED）成 10 m 掩膜，再用 `distance_transform_edt(~mask)*10` 得距离（m） | `outputs/distance_layers.json`；道路掩膜 4.02% 像元、水体掩膜 0.39%；道路距离中位 3,080.2 m、最大 11,561.0 m；水体距离中位 3,070.8 m；道路掩膜内距离为 0、AOI 最远 11.5 km 合理 |
| 步骤 5：标准化、打分与加权叠置 | 4 层打分：坡度分段反转（≤2° 100 → >15° 10）、WorldCover 查表（10→85、30→90、40→60、50→35、60→70、80→10）、道路距离分段（≤100 m 90 → >2,000 m 20）、水体距离分段避让（≤100 m 25 → >2,000 m 95）；权重和断言=1；输出 Float32 得分图与分位数 5 级图 | `outputs/weights_and_scores.json`、`outputs/suitability_base.tif`、`outputs/suitability_base_classes.tif`、`outputs/suitability_base.png`、`outputs/suitability_area_by_class.csv`；基准得分 26.75–92.25、均值 65.77、SD 7.72；分级阈值 58.75/63.75/67.75/71.25；1–5 级面积 33.99/48.66/44.19/24.19/60.53 km²；水体像元均分 51.70 < 非水体 65.83 |
| 步骤 6：敏感性分析 | 另算地形优先、可达优先两套权重得分；各取 P90 为阈值得前 10% 高适宜二值集，两两求 Jaccard 与全像素 Spearman；统计各套高适宜区的 WorldCover 构成；写出三套完整 GeoTIFF | `outputs/sensitivity_metrics.csv`、`outputs/sensitivity_class_composition.csv`、`outputs/sensitivity_comparison.png`、`outputs/sensitivity_jaccard.png`、`outputs/suitability_terrain_first.tif`、`outputs/suitability_access_first.tif`；Jaccard 0.657/0.632/0.462，Spearman 0.867/0.867/0.652；前 10% 高适宜像元 226,216 / 253,146 / 258,428 |

## 运行方式

```powershell
# 仓库根执行；任意 cwd 均可
python 示例/第二季/2-03/run.py
python -m pytest 示例/第二季/2-03/tests -q   # run.py 末尾也会自动跑并写入 outputs/pytest_output.txt
```

- **依赖**：Python 3.12 + osgeo.gdal 3.13.4 + geopandas 1.2.1 + shapely 2.2.0 + scipy 1.18.1 + numpy + pandas + matplotlib + pytest。
- **预计耗时**：本机约 16 秒（距离变换与三套得分约 2 s，写 4 幅 GeoTIFF 与 3 张图约 12 s）。无随机过程（除无）；结果确定可复现。
- **联网**：不需要；数据只读自 `数据/`，输出只写本集 `outputs/`。
- **体积**：`outputs/` 合计约 5.74 MB（4 幅 DEFLATE 压缩 GeoTIFF 合计约 3.0 MB、3 张 PNG 约 2.2 MB，其余 JSON/CSV 不足 30 KB），略高于规范建议的 5 MB、低于 10 MB 上限；已压缩栅格，未复制原始大文件。

## 实测结果（本机实跑）

- **模板与输入**：DEM、slope、WorldCover 均为 1640×1290、EPSG:32648、10 m，geoTransform 完全一致；WorldCover 唯一值仅 10/30/40/50/60/80；slope 0–24.706°、均值 2.412°、SD 1.566°；都江堰对照 slope 均值 27.81°、最大 84.87°（用于说明成都 AOI 地势平缓、放大了地形权重也不会剧烈改变结果）。
- **距离层**：道路掩膜 4.02% 像元、水体掩膜 0.39%；道路距离中位 3,080.2 m、均值 3,844.8 m、最大 11,561.0 m；水体距离中位 3,070.8 m、均值 4,017.4 m、最大 11,546.7 m。
- **打分层统计**（min/max/mean/std）：坡度 10/100/90.50/10.71；WorldCover 10/90/54.13/22.86；道路距离 20/90/43.09/30.14；水体距离 25/95/83.44/18.21。
- **基准权重 0.25/0.25/0.30/0.20**：得分 26.75–92.25，均值 65.77、SD 7.72；分位阈值 58.75/63.75/67.75/71.25；5 级面积依次 33.99 / 48.66 / 44.19 / 24.19 / 60.53 km²（约 20% 像元/级，最高级像元最多因分值离散并列）。水体像元均分 51.70，明显低于非水体 65.83；前 10% 高适宜区中水体像元 0 个。
- **三套权重敏感性**：
  - 得分统计：基准 65.77±7.72（26.75–92.25）；地形优先 74.50±6.74（28.50–95.00）；可达优先 58.46±12.41（28.50–91.25）。
  - P90 阈值（前 10% 高适宜）：基准 74.75（226,216 像元，22.6 km²）、地形优先 81.75（253,146 像元，25.3 km²）、可达优先 77.50（258,428 像元，25.8 km²）。因离散得分在阈值处并列，高适宜像元占比 10.7%–12.2%，略高于名义 10%。
  - Jaccard（前 10% 高适宜区）：基准 vs 地形优先 **0.6566**、基准 vs 可达优先 **0.6320**、地形优先 vs 可达优先 **0.4617**。
  - Spearman（全像素得分）：基准 vs 地形优先 **0.8667**、基准 vs 可达优先 **0.8674**、地形优先 vs 可达优先 **0.6518**。
  - 高适宜区 WorldCover 构成：基准——树木 46.52%、建成区 41.93%、裸地 4.57%、农田 3.51%、草地 3.47%、水体 0%；地形优先——草地升至 19.56%、树木 32.40%、建成区 41.31%；可达优先——建成区升至 55.44%、树木 35.91%、草地 1.82%。三套权重水体占比均为 0.00%。
- **解释**：排序层面（Spearman 0.87）较稳，但“前 10% 高适宜区”集合层面（Jaccard 0.63–0.66）中等重合；地形优先把草地拉进高适宜区（19.56%），可达优先把建成区拉高到 55.44%，说明结论对“什么算高适宜”的权重与阈值口径敏感。地形层 SD 仅 10.71 且均值 90.50（成都平缓），是地形权重变化对排序影响有限的原因；WorldCover 与道路距离 SD 大（22.86 / 30.14），是集合翻转的主要来源。不能把“排序相关高”读成“权重无关”。
- **自检**：`outputs/pytest_output.txt` 4 passed；`run.py` 内全部 `[CHECK] PASS`。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：模板、WorldCover/坡度统计、距离层、打分统计、权重、分级面积、敏感性指标、水体检查与 pytest 结果 |
| `outputs/input_stats.json` | 三份输入栅格的模板、几何变换、坡度分位数/占比、WorldCover 类别、都江堰对照 |
| `outputs/worldcover_stats.csv` | WorldCover 六类编码、中文标签、像元数、占比、面积（km²） |
| `outputs/slope_distribution.csv` | 坡度 min/max/mean/std、P50/P90/P95/P99、≤2° 与 >5°/>8°/>15° 占比、都江堰对照 |
| `outputs/distance_layers.json` | 道路/水体掩膜占比与 EDT 距离统计（中位/均值/最大） |
| `outputs/weights_and_scores.json` | 4 个准则层的方向、分段断点、分值表、三套权重、各层得分统计、水体像元均分与等级阈值 |
| `outputs/suitability_area_by_class.csv` | 基准 5 级分级的像元数、面积（km²）、占比、得分范围 |
| `outputs/sensitivity_metrics.csv` | 三套权重的 P90 阈值、高适宜像元数/占比，以及三对 Jaccard/Spearman |
| `outputs/sensitivity_class_composition.csv` | 三套权重前 10% 高适宜区的 WorldCover 构成（%） |
| `outputs/suitability_base.tif` | 基准权重 0–100 适宜性得分（Float32，1640×1290，EPSG:32648，DEFLATE+PREDICTOR=3 分块压缩） |
| `outputs/suitability_base_classes.tif` | 基准得分按分位数分 5 级（Byte，1–5 级，同网格，DEFLATE 压缩） |
| `outputs/suitability_terrain_first.tif` | 地形优先权重得分（Float32，同网格，压缩） |
| `outputs/suitability_access_first.tif` | 可达优先权重得分（Float32，同网格，压缩） |
| `outputs/suitability_base.png` | 双面板图：基准得分图 + 5 级分级图，含色带、分位阈值、统计标注与数据署名 |
| `outputs/sensitivity_comparison.png` | 2×2 图：三套权重得分图（共用 45–92 色标）+ 前 10% 高适宜像元数柱状图 |
| `outputs/sensitivity_jaccard.png` | 敏感性图：Jaccard/Spearman 柱状图 + 三套权重高适宜区 WorldCover 构成堆叠条 |
| `outputs/pytest_output.txt` | `pytest tests -q` 输出（4 passed） |
| `tests/test_suitability.py` | 4 个 pytest 用例：模板/输入统计、权重与打分层、4 幅 GeoTIFF 规格与分级、敏感性数字与产物 |
| `AI_AUDIT.md` | 针对文案“AI 翻车现场”的逐条对策与验证记录 |

## 数据、许可与边界

- `数据/05_土地覆盖/worldcover_2021_chengdu.tif`：ESA WorldCover 2021 v200（CC BY 4.0），10 m，tile N30E102。
- `数据/04_DEM与地形/dem_chengdu_30m.tif`、`slope_chengdu.tif`、`slope_dujiangyan.tif`：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0；底层 NASA/USGS SRTM 公有领域）；约 30 m 源重采样到 10 m，垂直精度约 ±10 m，仅教学。
- `数据/02_城市OSM/chengdu_osm.gpkg` 的 roads（7,685）与 water（160）：© OpenStreetMap contributors（ODbL 1.0），获取日期 2026-12-27。
- 未使用已弃用的 IO LULC 数据（在 `数据/_unused/`）。
- **打分口径**：坡度、道路距离、水体距离用分段函数；WorldCover 查表；水体距离按**避让退距**成本型（越近越低分）而非亲水效益型；全部为教学示意，分值主观、阈值凭 P50/P90 设定，不代表真实规划评价标准。
- **数据边界**：成都 AOI 地势平缓（坡度均值 2.412°、高差约 62 m），地形层区分度有限，不能据此评价山地城市；10 m 栅格距离为 EDT 近似，与点到线精确距离有差异；WorldCover 自身有分类误差（约 10 m 参考分类），不是真值；OSM 道路/水体完整性取决于贡献。
- 所有栅格与结果**仅用于方法教学，不用于正式规划、选址或投资决策**；公开传播地图须按《地图管理条例》履行审核。图件与报告已标注数据署名与口径。

## 外部环境与预演说明

本集**没有未在本机实跑的外部工具**，`meta.json.unverified_external` 为空数组；未使用 WhiteboxTools、QGIS、rasterio 等。如换环境，GDAL ≥ 3.1（GTiff DEFLATE/ZLEVEL）、scipy、geopandas 与中文字体齐备即可复现。

## 作业与自检

作业要求一版适宜性评价：≥4 个准则层、统一 10 m 网格、基准图与分级图、≥2 套替代权重敏感性对比（Jaccard、面积变化）、权重与打分依据表、`AI_AUDIT.md`。本示例逐项对应：

1. **同网格**：输入输出均 1640×1290、EPSG:32648、10 m，4 幅 GeoTIFF 已在 `test_regional_rasters_same_grid` 中断言。
2. **WorldCover 最近邻**：类别层直接用模板像素查表（无重采样），唯一值仅 10/30/40/50/60/80；没有对类别层做双线性/平均。
3. **方向与权重**：坡度成本型反转、水体距离避让成本型、道路可达效益型；权重和=1 并在 `weights_and_scores.json` 写明依据。
4. **敏感性**：三套权重，Jaccard、Spearman、面积与高适宜区地类构成均有实测，并解释了“排序较稳（0.87）但前 10% 集合仅中等重合（0.63–0.66）”及地形层低 SD 的原因。
5. **限制声明**：成都坡度平缓、10 m 距离近似、分值主观、WorldCover 误差、不用于正式规划。

自检命令：

```powershell
python 示例/第二季/2-03/run.py
python 示例/verify_examples.py --ep 2-03
gdalinfo -json 示例/第二季/2-03/outputs/suitability_base.tif   # 核对 size=[1640,1290]、EPSG:32648
```
