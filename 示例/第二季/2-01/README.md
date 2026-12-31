# 2-01｜把批处理做成流水线：GDAL + Python + 测试，让“重跑”不心虚

- **对应视频文案**：[2-01_把批处理做成流水线.md](../../../视频文案/第二季/2-01_把批处理做成流水线.md)
- **演示入口**：从仓库根执行 `python 示例/第二季/2-01/run.py`（也支持任意 cwd；本机实测约 14 秒，主要是 6 个 unittest 的两次临时重跑）。
- **本机实测状态**：已验证（GDAL 3.13.4 + Python 3.12，`verified: true`），全部 7 个演示步骤与加分项均有真实产物。
- **外部预演项**：无。本集只用本机已装的 GDAL 与标准库 `unittest`，没有 Docker/PostGIS/QGIS 等外部依赖。

## 这一集演示什么

把“一把梭的批处理脚本”升级为**可重跑流水线**：先核对输入规格（S2 1640×1290×6、EPSG:32648、NoData 0；DEM 483.36–544.96 m、NoData -9999；SCL 类别占比），再让 `pipeline/run.py --config pipeline/config.json` 用一条命令完成 S2 堆栈裁剪（800×600×6，COG）与 DEM 重投影到 EPSG:4326（双线性，COG）。流水线读取 `manifest.json`，只有“manifest=verified **且** 当前输出重新 verify 通过”才 SKIP，否则重建；每一步写带时间戳的日志，配置错误退出码 2、步骤失败退出码 1；`pipeline/test_pipeline.py` 用标准库 unittest 在临时目录里把规格、幂等、自愈、坏配置、20 m 重采样全测一遍。本示例还把自己跑了一遍：首跑 → 重跑全 SKIP 且 mtime 不变 → 删掉 DEM 输出后只重建 DEM → bounds 反转非 0 退出，四次日志都保留在 `outputs/logs/`。

## 步骤对照表

| 文案步骤 | 本示例实现 | 产物 / 验证 |
|---|---|---|
| 步骤 1：输入核对 | `run.py` 的 `check_inputs()` 直接读 S2、DEM、SCL；用 `du.check` 断言尺寸/波段/CRS/NoData/统计；SCL 逐类计数 | `outputs/input_checks.json`、`outputs/scl_stats.csv`；S2 1640×1290×6、DEM 100% 有效、SCL 3/4/5/6/7/8/9 占比 4.53/37.04/55.931/0.087/0.142/0.627/1.643% |
| 步骤 2：单条命令裁剪 S2 | `pipeline/run.py` 的 `s2_clip` 调 `gdal.Warp`（等价 gdalwarp）：`outputBounds=[395000,3393000,403000,3399000]`、800×600、src/dst NoData 0、UInt16、COG+ZSTD | `outputs/pipeline/raw/s2_clip.tif`：800×600×6、EPSG:32648、NoData 0、有效 100.00% |
| 步骤 3：单条命令重投影 DEM | `dem_wgs84` 调 `gdal.Warp`：`dstSRS=EPSG:4326`、bilinear、src/dst NoData -9999、Float32、COG+ZSTD | `outputs/pipeline/processed/dem_wgs84.tif`：1736×1185、EPSG:4326、有效 98.16%、483.623–544.787 m；统计写入 `dem_wgs84_stats.json` |
| 步骤 4：写 `pipeline/config.json` | `pipeline/config.json` 声明输入、输出目录、bounds、尺寸、目标 CRS、重采样、`valid_ratio_min`、`force`；另有 `pipeline/config_20m.json` 演示 20 m 重采样 | 配置全部为仓库相对路径、UTF-8 合法 JSON；加载时校验 bounds 顺序、宽高与 pixel_size 互斥、CRS、重采样方法 |
| 步骤 5：写 `pipeline/run.py` 并首次运行 | `pipeline/run.py`：`s2_clip` / `dem_wgs84` 步骤函数 + `verify_output()` + manifest 幂等 + 日志；由 `run.py` 调用并记录耗时 | `outputs/logs/run_first.log`、`outputs/pipeline/manifest.json`；首次运行 1.48 s，两步均 `verified`，退出码 0 |
| 步骤 6：幂等与自愈演示 | 二次运行全 SKIP、mtime 不变；删除 `dem_wgs84.tif` 后再跑仅重建 DEM；用 bounds 反转的坏配置跑一次验证非 0 退出 | `run_second.log`（2 个 SKIP、mtime 不变）、`run_selfheal.log`（S2 SKIP、DEM OK）、`run_bad_config.log`（退出码 2、[FAILED] 定位参数错误） |
| 步骤 7：写并运行测试 | `pipeline/test_pipeline.py`：6 个 unittest，用临时目录与子进程覆盖规格/幂等/自愈/坏配置/缺输入/20 m 重采样 | `outputs/tests_output.txt`：`Ran 6 tests ... OK`；`run.py` 内断言 6 个测试通过 |
| 加分项（三选一） | 同时做了「输出 COG」与「SCL 云掩膜统计」：基准输出为 COG；`scl_stats.csv` 统计云/云影占比；另有 20 m 重采样配置验证（400×300） | `outputs/scl_stats.csv`（云+云影相关 8/9/10 类合计 2.27%）、`outputs/resample_20m_check.json`；20 m 大栅格仅校验后删除，控制体积 |

## 运行方式

```powershell
# 在仓库根执行；任意 cwd 亦可（脚本按自身位置定位仓库根）
python 示例/第二季/2-01/run.py

# 也可单独运行流水线与测试（仓库根）
python 示例/第二季/2-01/pipeline/run.py --config 示例/第二季/2-01/pipeline/config.json
python -m unittest discover -s 示例/第二季/2-01/pipeline -v
```

- **依赖**：Python 3.12 + `osgeo.gdal` 3.13.4（GDAL 自带 COG/ZSTD 驱动）、`numpy`、`matplotlib`；测试只用标准库 `unittest`。
- **预计耗时**：本机约 14 秒（首次裁剪 0.56 s、DEM 重投影 0.63 s；6 个 unittest 约 9 s，其余为配置校验、出图与四次流水线调用）。
- **联网**：不需要，数据全部来自课程仓库 `数据/`；输出只写本集 `outputs/`。
- **随机性**：流水线与测试无随机过程，结果确定可复现。

## 实测结果（本机实跑）

- **输入核对**：S2 堆栈 1640×1290、6 波段、EPSG:32648、NoData 0、10 m、有效像元 100.00%；DEM 1640×1290、EPSG:32648、Float32、NoData -9999、有效 100%、最小 483.364 m、最大 544.958 m、均值 508.864 m、标准差 9.532 m；SCL 共 2,115,600 像元，类别 3 云影 4.53%、4 植被 37.04%、5 非植被 55.931%、6 水体 0.087%、7 未分类 0.142%、8 中概率云 0.627%、9 高概率云 1.643%、2 暗区 0.002%；云相关（8/9/10）合计 2.270%。
- **首跑**（1.48 s）：`s2_clip` → 800×600×6、EPSG:32648、NoData 0、UInt16、有效 100.00%、3,946.87 KB；`dem_wgs84` → 1736×1185、EPSG:4326、NoData -9999、Float32、有效 98.16%、最小 483.623 m、最大 544.787 m、均值 508.866 m、4,014.24 KB。DEM 重投影后有效比例 98.16%（旋转后的边缘像元为 NoData），高程范围仍在 483–545 m 合理区间内。
- **第二次运行**：两步均为 `SKIP`（manifest=verified 且重新 verify 通过），S2 与 DEM 的 mtime 均未变化；流水线总耗时约 0.08 s。
- **自愈**：删除 `outputs/pipeline/processed/dem_wgs84.tif` 后重跑，`s2_clip` 仍 SKIP（mtime 不变），仅 `dem_wgs84` 重建（约 0.59 s），输出重新通过校验。
- **坏配置**：把 bounds 改为 `[403000, 3393000, 395000, 3399000]`，退出码 2，日志写入 `[FAILED] 配置校验失败: s2_clip.bounds 参数错误`，已有 S2 输出 mtime 不变。
- **测试**：`Ran 6 tests ... OK`（约 8–9 s）。6 个用例分别校验输出规格、二次运行 SKIP 且 mtime 不变、删 DEM 后仅重建 DEM、坏 bounds 退出码 2、输入缺失退出码 2、20 m 重采样输出 400×300 且像元 20 m。
- **20 m 重采样验证**：`pipeline/config_20m.json` 仅改 S2 的 `pixel_size_m=20`（width/height 置 null），产出 400×300、EPSG:32648、20 m 像元；为避免 outputs 超体积，验证后删除 20 m 栅格，只保留 `resample_20m_check.json`。
- **体积说明**：`outputs/` 合计约 8.83 MB。其中两幅 COG 合计约 7.76 MB（ZSTD + OVERVIEWS=NONE 已压到较小；S2 六波段与 Float32 DEM 本身信息量大），高于规范“建议 ≤5 MB”但低于 10 MB 上限；图件约 1.04 MB，其余 JSON/日志/CSV 均不足 6 KB。未再复制原始大文件。

## 产物清单

| 产物 | 内容 |
|---|---|
| `outputs/summary.json` | 全流程结构化摘要：输入核对、首跑/重跑/自愈/坏配置结果、测试结果、20 m 校验与产物列表 |
| `outputs/input_checks.json` | 步骤 1 三类输入的规格与统计（尺寸、CRS、NoData、高程统计、SCL 类别占比） |
| `outputs/scl_stats.csv` | SCL 每个类别的像元数、占比与中文标签（含云/云影说明） |
| `outputs/pipeline/raw/s2_clip.tif` | 步骤 5 首跑产物：S2 裁剪 COG，800×600×6，EPSG:32648，NoData 0 |
| `outputs/pipeline/processed/dem_wgs84.tif` | 步骤 5 首跑产物：DEM 重投影 COG，1736×1185，EPSG:4326，NoData -9999 |
| `outputs/pipeline/processed/dem_wgs84_stats.json` | DEM 重投影输出统计（有效比例、min/max/mean）与口径说明 |
| `outputs/pipeline/manifest.json` | 幂等清单：每一步的 status、output、耗时、verify_message 与 stats |
| `outputs/logs/run_first.log` | 首次运行日志（START/OK/verify 摘要，退出码 0） |
| `outputs/logs/run_second.log` | 第二次运行日志（两步 SKIP，mtime 不变） |
| `outputs/logs/run_selfheal.log` | 删除 DEM 输出后的自愈日志（S2 SKIP、DEM OK） |
| `outputs/logs/run_bad_config.log` | 坏配置日志（[FAILED] 参数错误，退出码 2） |
| `outputs/tests_output.txt` | `python -m unittest discover -s 示例/第二季/2-01/pipeline -v` 的完整输出（6 tests OK） |
| `outputs/resample_20m_check.json` | 20 m 重采样配置的校验结果（S2 400×300、EPSG:32648） |
| `outputs/pipeline_demo.png` | 双面板检查图：左为 S2 裁剪真彩色（B04/B03/B02），右为 DEM（EPSG:4326）高程渲染，含标题、色带、统计标注与数据署名 |
| `pipeline/config.json` | 主配置（输入、输出、bounds、800×600、EPSG:4326、bilinear、valid_ratio_min=0.99、force=false） |
| `pipeline/config_20m.json` | 20 m 重采样变体配置（pixel_size_m=20，输出到临时目录，校验后清理） |
| `pipeline/run.py` | 可独立运行的流水线：配置校验、两步 gdal.Warp、独立 verify、manifest 幂等、日志、退出码 |
| `pipeline/test_pipeline.py` | 6 个 unittest：规格、幂等、自愈、坏 bounds、缺输入、20 m 重采样（均在临时目录运行） |
| `AI_AUDIT.md` | AI 典型翻车点（只查文件存在、吞异常、NoData 混用、测试不校验）与本示例的对应防线 |
| `README.md` | 本说明 |

## 数据、许可与边界

- `数据/03_遥感影像/s2_l2a_20230903_stack.tif`、`数据/03_遥感影像/s2_S2A_20230903_SCL.tif`：Copernicus Sentinel-2 L2A 2023-09-03，免费开放、需署名；反射率 = DN×0.0001，0 为 NoData。
- `数据/04_DEM与地形/dem_chengdu_30m.tif`：Mapzen Terrain Tiles / SRTMGL1，CC BY 4.0（底层 NASA/USGS SRTM）；约 30 m 源数据重采样到 10 m 网格，垂直精度约 ±10 m，仅用于教学，不作工程测量。
- 输入数据只读；所有输出写在本集 `outputs/`，未写回 `数据/`。重投影后的 DEM 像元单位是度，不能当米用；S2 裁剪的 `-te` 必须在 EPSG:32648 下用米。SCL 仅作云/云影统计辅助，不是地表覆盖分类。
- 关于 20 m 重采样：配置已实际验证可产出 400×300、20 m 像元输出（`resample_20m_check.json`），但该 20 m 栅格与日志在验证后删除以控制 outputs 体积，重跑 `run.py` 会重新生成并校验后再清理。

## 外部环境与预演说明

本集**没有未在本机实跑的外部工具**，`meta.json.unverified_external` 为空数组。GDAL 3.13.4、COG/ZSTD 驱动、Python unittest 均为本机可用并已实跑；未使用 Docker、PostGIS、GeoServer、QGIS GUI 等。若换到其他机器，需保证 GDAL ≥ 3.1（COG 驱动）与中文字体（图件）。

## 作业与自检

作业要求提交 `pipeline/`（config、run.py、test_pipeline.py）、首跑与重跑日志、`AI_AUDIT.md` 与验收记录。本示例已经给出可运行版本；验收清单逐条对应：

1. **删除 outputs 后一条命令重建全部输出**：`run.py` 每次启动会清空 `outputs/pipeline` 与旧日志后从零重建；也可单独删除 `outputs/pipeline` 再跑 `pipeline/run.py --config pipeline/config.json`。
2. **第二次运行所有步骤 SKIP、mtime 不变**：由 `outputs/logs/run_second.log` 与 `run.py` 断言验证。
3. **删除任一输出后再跑只补该输出**：`run_selfheal.log` 与测试 `test_03` 覆盖。
4. **输入路径写错非 0 退出并定位步骤**：测试 `test_05` 与 `test_04` 覆盖，退出码 2 且日志记录 [FAILED]。
5. **unittest 全部通过且覆盖尺寸/CRS/NoData/幂等/错误路径**：6 个测试全过。

自检命令：

```powershell
python 示例/第二季/2-01/run.py
python 示例/verify_examples.py --ep 2-01
python -m unittest discover -s 示例/第二季/2-01/pipeline -v
```

把 `test_01` 中的 800×600 故意改成 640×480 再跑测试应变红，改回恢复绿色，可用来确认测试真的在检查规格而不是只查文件存在。
