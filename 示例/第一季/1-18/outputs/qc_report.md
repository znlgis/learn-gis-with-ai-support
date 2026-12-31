# 1-18 Brighton Beach 18 张样例质检报告

## 步骤 1 清单质检（本机实测）

- 清单 18 行；images/ 下 JPG 18 张；文件名一一对应 = True
- 分组 gps_ok,width,height：[{'gps_ok': 'yes', 'width': 1600, 'height': 900, 'count': 18}]
- gps_ok 全为 yes = True；bytes 合计 10,263,338

## 步骤 2 哈希校验（本机实测）

- DJI_0018.JPG SHA256 = 3E17EAEDF2B561A802FB9FC85163C2B5A5F60F4A2D645E3013FFA558B4E5D99C（与清单一致）
- 18 张 SHA256 与 bytes 全部匹配 = True（不匹配 0）

## 步骤 3 飞行几何波动（本机实测）

- 高度：198.31–198.71 m，波动 0.4 m（相机高度读数，不是相对航高）
- 间距：均值 15.03 m，最小 13.43 m，最大 25.86 m，极差 12.43 m，总路径 255.6 m
- 两段较大间距：25.86 m、25.42 m
- 方法：R=6371 km 球面近似，误差在米级；EXIF 高度 198.309 m 与清单 198.31 m 对应

## 步骤 4 ODM 最小命令（环境前提，未实跑）

- Docker 可用 = False；ODM 未执行；命令与目录前提见 outputs/odm_plan.md 与 ops/odm_plan.ps1

## 步骤 5 不依赖 ODM 的替代验证（本机实测）

- dem_chengdu_30m.tif：1640×1290，10 m，float32，EPSG:32648，483.36–544.96 m，均值 508.86 m（Mapzen/SRTMGL1，CC BY 4.0；不是无人机 DSM）
- lidar_plot.laz：782,682 点，EPSG:3857，Z 104.16–294.72 m，dataformat_id 7，压缩 True（USGS 3DEP 马里兰；不是本航片重建）
- lidar_dem.tif：191×196，2 m，均值 114.04 m，有效 53.57%（非本航片成果）
- dem_dujiangyan_30m.tif：1550×1463，839.51–2862.28 m，均值 1539.31 m（仅对照，非本航片成果）

## 步骤 6 失败判断与降级路径

- 见 outputs/odm_plan.md 第 5 节：先读日志 → 判断样本/覆盖/纹理/模糊/无 GCP → 先核对重叠再降 pc-quality/feature-quality → 本机替代验证。
