# 1-17｜一张照片怎么变成地图？摄影测量基础

- 对应视频文案：[1-17_一张照片怎么变成地图：摄影测量基础.md](../../../视频文案/第一季/1-17_一张照片怎么变成地图：摄影测量基础.md)
- 演示入口：`python 示例/第一季/1-17/run.py`（仓库根执行；任意 cwd 也可）
- 本机实测状态：**已实跑通过**（Python 3.12、Pillow 13、pandas、numpy、PDAL 2.10.0、matplotlib；约 2 秒）
- 外部预演项：OpenDroneMap（ODM）重建 / Docker、QGIS 与商业空三软件（环境前提，未安装/未在本机实跑）

## 这一集演示什么

用 Brighton Beach 公开样例的 **18 张连续教学子集**（1600×900，DJI FC300S，2016-06-23，美国明尼苏达 Duluth 附近）讲清摄影测量从“照片清单”出发的基本功：数清 18 张而非 77 张全量；逐张校验 SHA256 与 EXIF（GPS 度分秒换算、高度 198.309 m）；按球面近似计算相邻像主点间距（均值 15.03 m、总路径 255.6 m、两段明显偏大 25.86 m / 25.42 m）；并在**明确假设** FOV=80°、H=198.55 m 下演示覆盖宽度与重叠率公式（W=333.2 m，重叠 95.5% / 92.2% / 96.0%）——这些是公式示例，不是实测相机参数。随后用目录扫描证明数据中没有 GCP、没有相机内参、没有任何 ODM 重建产物，并用 PDAL 读取 LiDAR 对照点云（USGS 3DEP 马里兰，**不是本航片、不是成都**）。ODM 重建与空三软件本机不可用，只保留预演脚本与失败降级说明。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：查看清单，数清 18 张照片 | 读取 `image_inventory.csv`，按 gps_ok/width/height 分组，核对 `images/` 下 JPG 数量与文件名，汇总 bytes | 18 行、18 张 JPG、文件名一一对应；分组 `yes, 1600, 900` × 18；bytes 合计 10,263,338（约 9.8 MiB）；`outputs/inventory_qc.json`、`outputs/results.md` |
| 步骤 2：哈希校验与 EXIF 读取 | 对 18 张计算 SHA256 并与清单逐张比对；Pillow 读取 DJI_0018 的 Make/Model/DateTime 与 GPS DMS，换算十进制度；全 18 张 EXIF 尺寸/GPS 与清单核对 | DJI_0018 SHA256 = `3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C`（18 张全部匹配）；1600×900、DJI FC300S、2016:06:23 16:31:59；GPS 46°50′33.3855″N → 46.842607°、91°59′40.4156″W → −91.994560°、Alt 198.309 m；`outputs/inventory_qc.json.exif` |
| 步骤 3：计算相邻间距与重叠估算 | 球面近似（R=6371 km）逐段计算 17 段间距（输出 `outputs/spacing.csv`）；按假设 FOV=80°、H=198.55 m 计算 W 与逐段重叠率 | 间距均值 15.03 m、最小 13.43 m、最大 25.86 m、总路径 255.6 m；较大两段 25.86 m、25.42 m；W=333.2 m，重叠均值 95.5%、最小 92.2%、最大 96.0%；`outputs/photo_geometry.png` |
| 步骤 4：查看照片、核对边界与 LiDAR 对照 | 生成 18 张接触表；扫描数据目录边界（GCP/ODM/内参字段为 0）；PDAL `info --summary` 读取 `lidar_plot.laz` | `outputs/photo_contact_sheet.png`（6×3 缩略图）；边界：GCP 0、ODM 产物 0、相机内参字段 0；LiDAR：782,682 点、EPSG:3857、dataformat_id 7、Z 104.16–294.72 m，USGS 3DEP 马里兰 Poolesville 附近（非本航片、非成都）；`outputs/lidar_summary.json` |
| 步骤 5（环境前提，需预演）：ODM 重建与空三软件 | 检测 Docker/ODM 不可用；生成预演脚本与配置；不执行重建，不声称生成正射/DSM；给出失败判断与降级顺序 | `ops/odm_brighton.ps1`、`config/odm_plan.json`、`outputs/odm_plan.json`；`summary.json.odm.executed=false`；备选“18 张连续子集可能失败或只得到局部模型”已写入文档 |
| 作业图解（支撑） | 绘制摄影测量几何示意图：像平面、光心、地面点、基线、航高五要素齐全，并标注 GSD 公式与假设边界 | `outputs/photogrammetry_diagram.png` |

## 运行方式

```powershell
# 仓库根目录
python 示例/第一季/1-17/run.py
# 可选：检查 ODM 预演脚本（本机将提示 Docker 不可用并退出，不执行重建）
powershell -ExecutionPolicy Bypass -File 示例/第一季/1-17/ops/odm_brighton.ps1
```

- 依赖：Python 3.12、Pillow、pandas、numpy、matplotlib、PDAL 2.10 CLI（用于 LiDAR 对照步骤；若缺失会记录 `available=false`，不阻塞其余步骤）。
- 运行时间：本机约 2 秒；`outputs/` 约 1.8 MB（接触表 1.29 MB）。
- 不联网；不修改原始照片或数据；输出只写入本集 `outputs/`。

## 实测结果

本机实跑（2026-12-30）关键数字与文案预期全部一致，`du.check` 断言全部 PASS：

- 清单：18 行、images/ 下 18 张 JPG、文件名一一对应；`gps_ok=yes, width=1600, height=900` 共 18；bytes 合计 10,263,338；序列 DJI_0018.JPG–DJI_0035.JPG（原仓库 77 张全量中的 18 张连续子集）。
- 哈希：DJI_0018.JPG = `3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C`；18 张 SHA256 与 bytes 全部与清单一致（不匹配 0）。
- EXIF：DJI_0018 为 1600×900、DJI FC300S、2016:06:23 16:31:59；GPS 纬度 DMS (46, 50, 33.3855) N → 46.842607°、经度 DMS (91, 59, 40.4156) W → −91.994560°、Alt 198.309 m（清单 alt_m 198.31）；18 张尺寸与 EXIF GPS 全部吻合。
- 间距：17 段，均值 15.03 m、最小 13.43 m、最大 25.86 m、总路径 255.6 m；两段较大间距 25.86 m、25.42 m。
- 假设估算（FOV=80°、H=198.55 m）：W = 2×198.55×tan40° = 333.2 m；估算重叠率均值 95.5%、最小 92.2%、最大 96.0%。**均为假设值，非实测相机参数**，不可据此声称完整航带重叠率或正射精度。
- 边界：GCP 文件 0、ODM 重建产物 0、相机内参字段 0。
- LiDAR 对照：`lidar_plot.laz` 782,682 点，X −8,675,299.26~−8,674,919.30、Y 4,809,803.70~4,810,193.70、Z 104.16~294.72 m，EPSG:3857，dataformat_id 7（含 RGB），LAZ 压缩；USGS 3DEP 马里兰（约 −77.93°E、39.61°N），**不是本航片、不是成都**。
- ODM：未执行（`summary.json.odm.executed=false`）。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：清单、哈希、EXIF、间距、假设重叠、数据边界、LiDAR 对照、ODM 预演状态 |
| `outputs/results.md` | 人读版实测结果（步骤 1–5） |
| `outputs/inventory_qc.json` | 清单分组、18 张哈希比对、DJI_0018 与全 18 张 EXIF、间距、重叠假设、边界与 LiDAR 对照明细 |
| `outputs/spacing.csv` | 17 段相邻间距与假设重叠率（segment、from_photo、to_photo、distance_m、assumed_ground_width_m、assumed_overlap_pct） |
| `outputs/lidar_summary.json` | PDAL `info --summary` 解析出的点云摘要（点数、范围、CRS、格式、压缩、非本航片说明） |
| `outputs/odm_plan.json` | ODM 预演配置：输入目录、命令、若成功预计产物、失败原因与降级顺序、`executed=false` |
| `outputs/photo_geometry.png` | 18 张像主点轨迹（相对米坐标）+ 17 段间距柱状图 + 假设重叠率曲线 |
| `outputs/photogrammetry_diagram.png` | 摄影测量几何示意图：像平面、光心、地面点、基线、航高（对应作业图解） |
| `outputs/photo_contact_sheet.png` | 18 张航片 6×3 接触表（含来源与许可标注） |
| `ops/odm_brighton.ps1` | ODM 预演脚本：`docker --version` 检查 + 数据集/18 张 JPG 检查 + docker run 命令（本机未执行） |
| `config/odm_plan.json` | ODM 参数、挂载与失败降级配置（与 `outputs/odm_plan.json` 对应） |

## 数据、许可与边界

- `数据/06_点云与无人机/images/DJI_0018.JPG`–`DJI_0035.JPG`：pierotofy/drone_dataset_brighton_beach 连续 18 张子集（原仓库 77 张），等比缩至 1600×900（JPEG q88），保留 EXIF；**仓库许可 BSD-2-Clause（Copyright (c) 2017, Piero Toffanin），图片本身未单列许可**，仅课程教学使用，商业再分发前请联系原作者。
- `数据/06_点云与无人机/image_inventory.csv`：课程加工的清单（filename,width,height,lat,lon,alt_m,gps_ok,sha256,bytes）。
- `数据/06_点云与无人机/LICENSE_brighton_beach_BSD-2-Clause.txt`：仓库许可原文（1,319 B）。
- `数据/06_点云与无人机/lidar_plot.laz`：USGS 3DEP `MD_PotomacP2_TB_2021`（公有领域），马里兰 Poolesville 附近，**不是这 18 张照片的重建结果，也不是成都**；本集仅作“不同地点/不同来源”的 LiDAR 对照。
- `数据/04_DEM与地形/dem_chengdu_30m.tif`：Mapzen/SRTMGL1，CC BY 4.0；成都地形 DEM，**不是无人机 DSM**，本集仅在边界说明中提及。
- **已知数据边界**：18 张是连续子集而非完整航带；无 GCP、无 RTK、无相机内参、无地面高程；EXIF 高度约 198 m 是相机高度读数，不等于相对航高；没有相机内参和像元尺寸就不能报 GSD；没有视场角就不能报实测重叠率；没有 GCP/RTK 不能承诺正射精度；本数据包不含任何 ODM 重建产物。球面近似间距误差在米级，只作教学与航线检查，不作工程控制。

## 外部环境与预演说明

- **OpenDroneMap（ODM）重建**（环境前提，未安装，未在本机实跑）：本机无 Docker，未运行 ODM，也未生成任何正射/DSM。`ops/odm_brighton.ps1` 提供 `docker --version` 检查与最小 `docker run` 命令（`--project-path /datasets brighton`，数据集目录下直接含 `images/`；`--orthophoto-resolution 5 --dsm --dtm --feature-quality medium --pc-quality medium --max-concurrency 4`）。`config/odm_plan.json` 与 `outputs/odm_plan.json` 记录配置与失败降级顺序。成片录制前须在装有 Docker 的环境预演并录屏，并准备“18 张连续子集可能失败或只得到局部模型”的备用说明。
- **QGIS / 商业空三软件**（环境前提，未安装/未实跑）：本集未在 QGIS 或 Agisoft/ContextCapture 中查看或重建；接触表与示意图均由本机脚本生成。
- 降级路径：本机可做且已做的是步骤 1–4 的清单、哈希、EXIF、间距、边界扫描与 LiDAR 对照；若未来有重建输出，再按 `gdalinfo -stats` 检查范围、像元与 NoData。

## 作业与自检

- 作业“从照片到正射/DSM 图解 + 18 张间距与重叠估算 + 100 字风险说明”：① 图解 → `outputs/photogrammetry_diagram.png`（含像平面、光心、地面点、基线、航高）；② 间距与重叠 → `outputs/spacing.csv` 与 `outputs/photo_geometry.png`，注意 FOV/H 为假设；③ 风险说明要点：无 GCP/RTK、非完整航带（18/77 张）、无相机内参/地面高程、不承诺正射精度、FOV 与 H 为假设、图片未单列许可仅教学使用。
- 自检命令：

```powershell
python 示例/第一季/1-17/run.py
python 示例/verify_examples.py --ep 1-17
# 脚本输出应包含：
# spacing mean=15.03 min=13.43 max=25.86 total=255.6
```

脚本断言覆盖：18 行/18 张/文件名对应/分组/bytes、DJI_0018 SHA256、18 张哈希一致、EXIF 尺寸/相机/时间/GPS 换算、全 18 张 EXIF 吻合、间距 mean/min/max/total 与两段大间距、W=333.2 与重叠 95.5/92.2/96.0（假设）、无 GCP/内参/ODM 产物、LiDAR 点数与 Z 范围。全部通过后退出码为 0。
