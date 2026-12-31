# AI_AUDIT｜2-01 可重跑流水线

本文件记录本集示例针对“AI 翻车现场”的对应设计与实测证据，避免只凭 AI 说“跑通了”。

## 文案中的 4 类典型错误与对策

| AI 常见错误 | 本示例的对策 | 实测证据 |
|---|---|---|
| 把幂等写成 `if exists(out): return`，不校验规格 | manifest 只有 `status=verified` **且** `verify_output()` 重新打开文件检查尺寸/波段/CRS/NoData/有效比例/高程范围通过后才 SKIP；否则重建 | 删掉 `dem_wgs84.tif` 后再跑，`run_selfheal.log` 显示 S2 仍 SKIP、DEM 重建；`test_03` 断言 S2 mtime 不变 |
| `try/except: print(e)` 吞异常，退出码仍为 0 | 配置错误返回 2、步骤失败返回 1；日志以 `[FAILED]` 记录失败步骤与错误；已有输出不会被删除 | 把 bounds 改成 403000→395000 后 `run_bad_config.log` 有 [FAILED]，退出码 2；`test_04`/`test_05` 断言非 0 |
| 测试只查“文件存在” | 6 个 unittest 独立校验尺寸、波段、CRS、NoData、有效比例、高程范围、幂等 mtime、自愈、错误路径、20 m 重采样 | `outputs/tests_output.txt`：Ran 6 tests OK；测试都在临时目录跑，不依赖正式产物 |
| 乱改 NoData：S2 的 0 当 -9999，或把 DEM 的 -9999 当有效值 | S2 固定 NoData=0，DEM 固定 NoData=-9999；统计时先按各自 NoData 掩膜；重投影后 DEM 有效比例 98.16% 如实记录 | `input_checks.json` 与 `dem_wgs84_stats.json`；S2 有效 100%，DEM 有效像元 98.16%、高程 483.623–544.787 m |

## 额外的人工复核要点

- **独立于流水线复算**：`run.py` 的 `check_inputs()` 不读流水线 manifest，而是直接打开原始 GeoTIFF 用 NumPy 统计，与 `verify_output()` 的读取结果相互独立；图件再从输出 GeoTIFF 读取渲染，三者一致。
- **COG 压缩与体积**：ZSTD + OVERVIEWS=NONE 把 S2 六波段与 Float32 DEM 压到各约 4 MB，outputs 合计 8.83 MB（超 5 MB 建议、低于 10 MB 上限），已在 README 如实说明；20 m 重采样栅格验证后删除，仅保留校验 JSON。
- **20 m 选项**：`pipeline/config_20m.json` 用 `pixel_size_m=20` 走 `xRes/yRes`（模拟 `-tr 20 20`），验证输出 400×300、像元 20 m，避免“写了配置但从没跑过”。
- **判断边界**：本集没有调用 AI 生成数据或数字；所有数字由 GDAL 读取真实数据算出。AI 只用于起草实现与文档结构，最终以本机实跑结果为准。
