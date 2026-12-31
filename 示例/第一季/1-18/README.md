# 1-18｜无人机航测：从照片到正射与点云

- 对应视频文案：[1-18_无人机航测：从照片到正射与点云.md](../../../视频文案/第一季/1-18_无人机航测：从照片到正射与点云.md)
- 演示入口：`python 示例/第一季/1-18/run.py`（仓库根执行；任意 cwd 也可）
- 本机实测状态：**已实跑通过**（Python 3.12、pandas、Pillow、GDAL 3.13.4、PDAL 2.10.0、matplotlib；约 2 秒）
- 外部预演项：OpenDroneMap（ODM）重建与 Docker、QGIS 查看正射/DSM、WebODM / 商业空三软件（环境前提，未安装/未在本机实跑）

## 这一集演示什么

以 Brighton Beach 18 张教学子集为对象，走一遍“航测任务开工前”的质检与复现计划：清单质检（18 行 = 目录 18 张 JPG、gps_ok/width/height 分组、bytes 合计 10,263,338）、18 张 SHA256 与字节数逐张校验、飞行几何波动检查（相机高度读数 198.31–198.71 m，波动 0.4 m；相邻间距均值 15.03 m、范围 13.43–25.86 m、极差 12.43 m、总路径 255.6 m，两段较大间距 25.86 m / 25.42 m）。随后给出 ODM 最小命令、目录前提、若运行成功预计产物、失败判断与降级顺序——**本机无 Docker/ODM，未执行重建**，因此不声称已生成正射或 DSM。作为不依赖 ODM 的替代验证，本示例用 GDAL 与 PDAL 读取成都地形 DEM（非无人机 DSM）和 USGS 3DEP 马里兰 LiDAR 点云/DEM（非本航片、非成都），并把边界标注在图面与报告中。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：清单质检（本机实测） | 读取 `image_inventory.csv`，按 gps_ok/width/height 分组，核对 images/ 下 JPG 数量与文件名，汇总 bytes | 18 行；images/ 18 张 JPG；文件名一一对应；分组 `yes, 1600, 900` × 18；gps_ok 全 yes；bytes 10,263,338；`outputs/qc_report.md`、`outputs/qc_report.json` |
| 步骤 2：哈希校验（本机实测） | 对 18 张计算 SHA256 并比对清单与字节数；输出 DJI_0018 哈希 | 18 张全部匹配（不匹配 0）；DJI_0018.JPG = `3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C`；`outputs/qc_report.json.hash` |
| 步骤 3：飞行几何波动检查（本机实测） | 球面近似计算 17 段间距，统计高度与间距波动，并与 EXIF 高度 198.309 m 交叉核对 | 高度 198.31–198.71 m、波动 0.4 m；间距 mean 15.03、min 13.43、max 25.86、range 12.43、total 255.6 m；两段较大 25.86 / 25.42 m；`outputs/flight_geometry.png` |
| 步骤 4：ODM 最小命令（环境前提，需预演，未在本机实测） | 检测 Docker 不可用；记录命令、目录前提、挂载、若成功预计产物与验证方式；不执行、不声称已生成 | `outputs/odm_readiness.json`（`executed=false`、`docker_available=false`）、`outputs/odm_plan.md`、`ops/odm_plan.ps1`、`config/odm_run_plan.json` |
| 步骤 5：不依赖 ODM 的替代验证（本机实测） | GDAL 读取 `dem_chengdu_30m.tif`（及都江堰 DEM 对照）；PDAL 读取 `lidar_plot.laz`；GDAL 读取 `lidar_dem.tif`；全部明确“非本航片成果” | 成都 DEM：1640×1290、10 m、Float32、EPSG:32648、483.36–544.96 m、均值 508.86 m；LiDAR：782,682 点、EPSG:3857、Z 104.16–294.72 m；lidar_dem：191×196、2 m、均值 114.04 m、有效 53.57%；`outputs/validation_stats.json`、`outputs/dem_lidar_validation.png` |
| 步骤 6：失败判断与降级路径（需预演） | 写入任务书与复现计划：失败原因分类、降级顺序、替代展示与环境前提 | `outputs/odm_plan.md` 第 5 节；`summary.json.odm.caveats` |
| 作业任务书（支撑） | 生成 1 页《Brighton Beach 18 张样例航测任务书与复现计划》：测区、航线参数（实测/假设）、GCP 布设示意、质检表、ODM 预演 | `outputs/odm_plan.md`、`outputs/qc_report.md`、`outputs/flight_geometry.png` 右下 GCP 示意 |

## 运行方式

```powershell
# 仓库根目录
python 示例/第一季/1-18/run.py
# 可选：检查 ODM 预演脚本（本机提示 Docker 未安装，仅打印命令，不执行）
powershell -ExecutionPolicy Bypass -File 示例/第一季/1-18/ops/odm_plan.ps1
```

- 依赖：Python 3.12、pandas、Pillow、numpy、matplotlib、GDAL 3.13+、PDAL 2.10 CLI（LiDAR/DEM 读取；缺失会降级记录，不阻塞清单/哈希/几何步骤）。
- 运行时间：本机约 2 秒；`outputs/` 约 1.3 MB；不联网；不修改原始数据。
- 输出写入本集 `outputs/`；配置/预演脚本位于 `ops/`、`config/`。

## 实测结果

本机实跑（2026-12-30）关键数字与文案预期全部一致，`du.check` 断言全部 PASS：

- 清单质检：18 行、images/ 18 张 JPG、文件名一一对应；`gps_ok=yes, width=1600, height=900` 共 18；gps_ok 全 yes；bytes 合计 10,263,338。
- 哈希：18 张 SHA256 与字节数全部匹配清单；DJI_0018.JPG = `3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C`。
- 飞行几何：高度 198.31–198.71 m、波动 0.4 m（EXIF 198.309 m 与清单 198.31 m 对应）；间距均值 15.03 m、最小 13.43 m、最大 25.86 m、极差 12.43 m、总路径 255.6 m；两段较大间距 25.86 m、25.42 m。
- 边界：数据目录 ODM 产物 0 个、GCP 文件 0 个、相机内参字段空；无 GCP/RTK、无相机内参，不报 GSD/相对航高与精度。
- ODM：Docker 不可用 = true（即未安装），ODM 未执行（`summary.json.odm.executed=false`）；`--orthophoto-resolution 5` 只是输出像元大小参数，不是 5 cm 精度承诺。
- 替代验证：成都 DEM 1640×1290、10 m、Float32、EPSG:32648、483.36–544.96 m、均值 508.86 m；都江堰 DEM 1550×1463、10 m、839.51–2862.28 m、均值 1539.31 m（仅对照）；LiDAR 782,682 点、EPSG:3857、Z 104.16–294.72 m、dataformat_id 7；`lidar_dem.tif` 191×196、2 m、均值 114.04 m、有效像元 20,053/37,436（53.57%）。
- 与文案差异/说明：本机 gdalinfo 对 lidar_dem 的均值为 114.04 m（文案“均值 114.036 m”，精度一致）；其余与文案预期一致。

## 产物清单

| 文件 | 内容 |
|---|---|
| `outputs/summary.json` | 结构化摘要：清单质检、哈希、飞行几何、边界、ODM 预演状态、替代验证 |
| `outputs/qc_report.md` | 质检报告：清单计数/分组、哈希、高度与间距波动、ODM 状态、DEM/LiDAR 对照 |
| `outputs/qc_report.json` | 质检结构化明细（18 张哈希表、清单分组、飞行几何、边界、ODM、验证） |
| `outputs/odm_plan.md` | 1 页航测任务书与复现计划：测区、航线参数实测/假设、GCP 布设示意、ODM 命令、失败判断与降级、验收自查 |
| `outputs/odm_readiness.json` | ODM 预检：Docker/ODM 不可用、命令、目录前提、若成功预计产物、注意事项（executed=false） |
| `outputs/validation_stats.json` | 成都/都江堰 DEM、LiDAR 点云与 LiDAR DEM 的 GDAL/PDAL 实测统计与非本航片声明 |
| `outputs/flight_geometry.png` | 航线轨迹、高度波动曲线、间距柱状图、建议 GCP 布设示意（标明本数据无 GCP） |
| `outputs/dem_lidar_validation.png` | 成都地形 DEM 与 USGS 3DEP 马里兰 LiDAR DEM 对照图（均标注“非本次无人机成果”） |
| `ops/odm_plan.ps1` | ODM 预演脚本：docker 检查、18 张 JPG 检查、docker run 命令（本机未执行） |
| `config/odm_run_plan.json` | ODM 最小命令与失败降级配置（与 `outputs/odm_readiness.json` 对应） |

## 数据、许可与边界

- `数据/06_点云与无人机/images/DJI_0018.JPG`–`DJI_0035.JPG`、`image_inventory.csv`、`LICENSE_brighton_beach_BSD-2-Clause.txt`：pierotofy/drone_dataset_brighton_beach 18 张连续子集，1600×900，保留 EXIF；**仓库 BSD-2-Clause（Piero Toffanin 2017），图片未单列许可**，仅课程教学使用，商业再分发前联系原作者。
- `数据/06_点云与无人机/lidar_plot.laz`、`lidar_dem.tif`：USGS 3DEP `MD_PotomacP2_TB_2021`（公有领域，马里兰 Poolesville 附近），**不是本次无人机重建成果、不是成都**。
- `数据/04_DEM与地形/dem_chengdu_30m.tif`、`dem_dujiangyan_30m.tif`：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）；成都地形 DEM 不是无人机 DSM；SRTM 重采样到 10 m 不新增真实细节，垂直精度约 ±10 m，仅作教学对照。
- **数据边界**：18 张是连续子集而非完整航带（原仓库 77 张）；无 GCP/RTK、无相机内参、无地面高程；EXIF 高度约 198 m 是相机高度读数，不是相对航高；不能报本样例 GSD 或正射/DSM 精度；数据包不含任何 ODM 重建产物；本集所有 DEM/LiDAR 对照均已标注“非本航片成果”；不把 18 张说成 77 张全量，不把 Brighton Beach 说成 CC0/公有领域。

## 外部环境与预演说明

- **OpenDroneMap（ODM）重建与 Docker**（环境前提，未安装，未在本机实跑）：本机无 Docker，未运行 ODM，未生成任何正射/DSM/点云。`ops/odm_plan.ps1` 只做预检与命令打印；`config/odm_run_plan.json` 与 `outputs/odm_plan.md` 保留完整命令、目录前提、若成功预计产物与验证方式。成片录制前须在装有 Docker 的环境预演并录屏，并准备“18 张连续子集可能失败或只得到局部模型”的备用说明。
- **QGIS 查看正射/DSM**（环境前提，未安装/未实跑）：本集未在 QGIS 中打开任何成果；如未来有 ODM 输出，可用 `gdalinfo -stats` 与 QGIS 核对范围/像元/NoData/值域。
- **WebODM / 商业空三软件**（环境前提，未安装/未实跑）：未使用 WebODM、Agisoft 或 ContextCapture；本集为流程讲解 + 预演方案。
- 降级路径：本机可做且已做的是步骤 1–3 的清单、哈希、飞行几何与步骤 5 的 DEM/LiDAR 替代验证；不把替代验证当作本次重建成果。

## 作业与自检

- 作业《Brighton Beach 18 张样例航测任务书与复现计划》：`outputs/odm_plan.md` 即 1 页任务书（测区、目标、航线参数区分实测/假设、GCP 布设示意、质检表、ODM 预演）；`outputs/qc_report.md` 为质检输出；`ops/odm_plan.ps1` 对应作业提交物 `odm_plan.ps1`（含 docker --version 检查与 docker run，注明未在本机实测）。
- 自检命令：

```powershell
python 示例/第一季/1-18/run.py
python 示例/verify_examples.py --ep 1-18
# 独立核对：
(Import-Csv 数据/06_点云与无人机/image_inventory.csv).Count   # 应输出 18
Get-ChildItem 数据/06_点云与无人机 -Recurse -Filter 'odm_*'    # 应无输出
```

脚本断言覆盖：清单 18 行/18 张/文件名对应/分组/bytes、18 张哈希与 DJI_0018 SHA256、高度 198.31–198.71（波动 0.4）、间距 mean 15.03/min 13.43/max 25.86/range 12.43/total 255.6 与两段大间距、EXIF 高度核对、无 ODM 产物/无 GCP、Docker 不可用且 ODM 未执行、成都 DEM 尺寸/像元/类型/值域、LiDAR 点数/Z 范围、lidar_dem 均值。全部通过后退出码为 0。
