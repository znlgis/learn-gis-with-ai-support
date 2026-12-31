# 1-02｜为什么你的地图会歪？10 分钟讲透坐标系和投影

- 对应视频文案：[1-02 坐标系与投影](../../../视频文案/第一季/1-02_坐标系与投影.md)
- 演示入口：`python 示例/第一季/1-02/run.py`（仓库根目录执行，也支持任意 cwd）
- 本机实测状态：步骤 1–5 已实跑并通过自检，`meta.verified=true`
- 外部预演项：步骤 6（选做）QGIS 叠加目视复核——环境前提，未在本机实跑，预演步骤见 `qgis/overlay_check.md`

## 这一集演示什么

这一集用四份真实课程数据回答“地图为什么会歪”：先给每份数据做 CRS 体检（图层、CRS 标签、坐标范围、单位、能否直接做米制缓冲），识破 Columbus “标签 EPSG:4326 但数值是局部平面坐标”的陷阱；再用 NGS 控制点表的真实 easting/northing 反过来验证 pyproj 的 NAD83 / UTM 18N 转换；最后把成都中心点分别转到正确的 EPSG:32648、展示用的 EPSG:3857 和错误示范 EPSG:26918，并实测 0.01° 在成都到底有多大。

关键结论：CRS 标签不等于数值含义；能否转回去不能证明投影用对；0.01° 在成都东西约 0.958 km、南北约 1.109 km，既不是 1 km 也不是正圆。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：读取四份数据的 CRS 与坐标范围 | 用 pyogrio 枚举 4 份数据共 12 个图层，记录要素数、CRS、范围、单位、米制缓冲适用性 | `outputs/crs_audit.csv`、`outputs/coordinate_checklist.md`；断言 land 127、roads 7685、parks 352、control_points 681、columbus 49 |
| 步骤 2：核对 NGS 控制点的属性与基准 | 统计水平/垂直基准、county、elev_m 与 ellipsoid_height_m 非空数、首行与第二行记录 | `outputs/ngs_attributes.json`；681 点全部 NAD 83，NAVD 88 为 648、缺失 33，elev_m 非空 648（-25.058～181.3 m），ellipsoid_height_m 34 |
| 步骤 3：用 pyproj 复现 NGS 的 easting/northing | 对全部 681 点做 EPSG:4326 → EPSG:26918 转换，与表值逐点求差 | `outputs/ngs_easting_northing_check.csv`；最大东向差 0.535 mm、北向差 0.530 mm（三位小数舍入）；第二点 AI4420 -> (324117.584, 4306588.745) |
| 步骤 4：成都中心点转换与“错误示范” | 对 (104.0668, 30.5728) 分别转 32648 / 3857 / 26918 并转回 4326 | `outputs/chengdu_transforms.csv`；32648=(410514.47, 3382629.69)，3857=(11584663.18, 3577392.49)，错用 26918=(589485.53, 16613300.19)，三者都能转回原点 |
| 步骤 5：量一量 0.01 度到底多大 | 用 pyproj.Geod 在 (104.0, 30.67) 构造 0.01° 方形并量测地线边长与面积 | `outputs/coordinate_measurements.json`、`outputs/crs_projection_overview.png`；东西 0.958 km、南北 1.109 km、方形面积 3.332 km²；1 km 经度差约 0.010435°、纬度差约 0.009020° |
| 步骤 6（选做）：在 QGIS 里叠一遍，看“歪”在哪里 | 环境前提，未在本机实跑；提供可审查的 QGIS 预演步骤、图层对照与靶值 | `qgis/overlay_check.md` |

## 运行方式

依赖：Python 3.12、geopandas 1.2+、pyogrio、pyproj 3.8+、shapely 2.2+、numpy、pandas、matplotlib（中文字体由 `示例/_shared/demo_utils.py` 自动选择）。无需联网，无需 GDAL 命令行，不写课程原始数据。

```powershell
# 仓库根目录
python 示例/第一季/1-02/run.py
```

实测耗时约 3.1 秒（Windows + PowerShell，本机）。脚本仅写 `示例/第一季/1-02/outputs/`，重复运行结果一致（本集无随机抽样）。

## 实测结果

以下均为本机实跑输出（非硬编码，脚本内用 `du.check` 断言）：

- **CRS 体检**：12 个图层。Natural Earth 四层、成都 OSM 六层、control_points 均为 EPSG:4326；Columbus 图层标签 EPSG:4326，但范围仅 (5.8749, 10.7886)–(11.2874, 14.7424)，实为局部平面坐标，判定“不可作位置图/不可直接做米制缓冲”。
- **NGS 控制点**：681 个 Point；horizontal_datum 全部 `NAD 83`；vertical_datum 为 `NAVD 88` 648 个、缺失 33 个；county 为 DISTRICT OF COLUMBIA 605、ARLINGTON 72、PRINCE GEORGES 3、C OF ALEXANDRIA 1；elev_m 非空 648（最小 -25.058 m、最大 181.300 m），ellipsoid_height_m 非空 34。
- **坐标复算**：681 点 EPSG:4326 → EPSG:26918 与表值最大绝对差东向 0.535 mm、北向 0.530 mm（表值保留 3 位小数造成的舍入）；首行 AH7372 (323377.741, 4306851.99)，第二行 AI4420 复算 (324117.584, 4306588.745)。
- **成都转换**：32648 = (410514.47, 3382629.69)；3857 = (11584663.18, 3577392.49)；错误示范 26918 = (589485.53, 16613300.19)。三组转回 EPSG:4326 都回到 (104.0668, 30.5728)，说明“能转回去”不能证明投影带/基准选对。
- **0.01° 实测**：以 (104.0, 30.67) buffer(0.01) 的包围盒计算，东西 0.958 km、南北 1.109 km，测地面积 3.332 km²；反推 1 km 经度差约 0.010435°、1 km 纬度差约 0.009020°。在成都用固定 0.01° 当 1 km 阈值，东西向会少算约 42 m。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：步骤状态、NGS 统计、三组成都转换、0.01° 实测、全部产物字节数 |
| `outputs/crs_audit.csv` | 12 个图层的 CRS 体检表（文件、图层、要素数、CRS、范围、单位、能否直接米制缓冲、结论） |
| `outputs/coordinate_checklist.md` | 作业用“坐标体检表”参考样例 + 三道投影选择题要点 + 自检记录 |
| `outputs/ngs_attributes.json` | NGS 控制点基准、county、高程/椭球高统计与首两行记录 |
| `outputs/ngs_easting_northing_check.csv` | 681 点源表 easting/northing 与 pyproj 复算逐点对照及残差（米） |
| `outputs/chengdu_transforms.csv` | 成都中心点在 32648 / 3857 / 26918 下的坐标与反算结果 |
| `outputs/coordinate_measurements.json` | 0.01° 缓冲的测地边长、面积、每公里对应度数 |
| `outputs/crs_projection_overview.png` | 左图：0.01° 方形与真 1 km 圆在 UTM 48N 局部坐标对比；右图：NGS 681 点复算残差分布（含图例、数据署名与教学边界说明） |
| `qgis/overlay_check.md` | 步骤 6（选做）QGIS 叠加检查的预演步骤、对照靶值与常见错误（环境前提，未在本机实跑） |

## 数据、许可与边界

- `数据/01_全球底图/natural_earth_110m.gpkg`：Natural Earth 110m，公有领域。
- `数据/02_城市OSM/chengdu_osm.gpkg`：© OpenStreetMap contributors，ODbL 1.0（2026-12-27 取数）。
- `数据/07_测量控制点/control_points.gpkg`：NOAA/NGS 华盛顿特区市中心 681 点，CC0 1.0；NAD83 / NAVD88，仅作已知点验算，**不是成都本地控制点**；elev_m 为 NAVD88 正高（含 -25.058 m 的真实低地负值），不是椭球高。
- `数据/09_社会经济统计/columbus_neighborhoods.gpkg`：GeoDa Data & Lab 教学数据，引用 Anselin (1988)，教学研究使用；源文件标签 EPSG:4326，但数值为局部平面坐标（约 5.9–14.7），不作位置图，其派生 `cx_m/cy_m/area_km2` 无真实物理意义。
- 边界：EPSG:32648 只适用于 UTM 48N 带内；EPSG:3857 只作网页展示，面积/距离统计不得直接使用；NAD83 与 CGCS2000 不能混用；所有数字用于教学演示，不作测量或工程依据。

## 外部环境与预演说明

- 本机无 QGIS GUI（未安装/未在 PATH），步骤 6 选做未在本机实跑，已在 `meta.unverified_external` 如实标注。
- 降级路径：本集核心全部由 Python（pyproj/geopandas）完成，QGIS 仅用于目视叠加确认；`qgis/overlay_check.md` 给出可审查的预演步骤、坐标靶值与预期结论，不声称已在 QGIS 中通过。
- 脚本不依赖 GDAL 命令行或任何外部服务，无联网需求。

## 作业与自检

对应作业：① 坐标体检表（≥3 份数据，含文件名、图层、CRS、坐标范围、单位、是否可做米制缓冲）；② 3 道投影选择题；③ 运行步骤 3、4 转换代码并提交输出。

- 坐标体检表可直接以 `outputs/coordinate_checklist.md` 为样例，并自行补一份自选项目数据。
- 转换输出见 `outputs/ngs_easting_northing_check.csv` 与 `outputs/chengdu_transforms.csv`；选择题要点见 `outputs/coordinate_checklist.md`。
- 一条自检命令（应输出约 (410514.47, 3382629.69)）：

```powershell
python -c "from pyproj import Transformer; print(Transformer.from_crs(4326,32648,always_xy=True).transform(104.0668,30.5728))"
```

- 完整复现并自动断言：`python 示例/第一季/1-02/run.py`，全部 `[CHECK] PASS` 且退出码 0 后，再跑 `python 示例/verify_examples.py --ep 1-02`。
