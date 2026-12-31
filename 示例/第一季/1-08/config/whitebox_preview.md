# 步骤 6（环境前提）｜WhiteboxTools 流域提取预演说明

> 环境前提，未在本机实跑：本机未安装 `whitebox_tools`（`shutil.which` 返回 None）。本集步骤 1–5 的元数据、抽样点、gdaldem 复现、填洼与 D8 汇流均用 GDAL/Python 实跑；步骤 6 仅提供目标命令、参考脚本与验收清单，**不伪造 Whitebox 输出**。

## 1. 安装与核对参数（目标环境）

```powershell
pip install whitebox
# 或下载 WhiteboxTools 可执行文件并加入 PATH；确认：
whitebox_tools --version
whitebox_tools --run=FillDepressions --help
```

不同版本参数名可能不同，以 `--help` 为准；例如 `--out_type=cells`、`--threshold`、`--pour_pts` 等需现场核对。

## 2. 推荐流程（与 1-08 文案步骤 6 对齐）

输入：`数据/04_DEM与地形/dem_dujiangyan_30m.tif`（1550×1463，EPSG:32648，10 m）。输出写到本集 `_wb_out/` 或临时目录，不要覆盖课程数据。

```powershell
whitebox_tools --run=FillDepressions --dem=数据/04_DEM与地形/dem_dujiangyan_30m.tif --output=_wb_out/dem_filled.tif
whitebox_tools --run=D8Pointer --dem=_wb_out/dem_filled.tif --output=_wb_out/d8_pointer.tif
whitebox_tools --run=D8FlowAccumulation --input=_wb_out/d8_pointer.tif --output=_wb_out/d8_accum.tif --out_type=cells
whitebox_tools --run=ExtractStreams --flow_accum=_wb_out/d8_accum.tif --output=_wb_out/streams.tif --threshold=1000
whitebox_tools --run=Watershed --d8_pntr=_wb_out/d8_pointer.tif --pour_pts=_wb_out/outlet.shp --output=_wb_out/watershed.tif
```

参考脚本：`pipeline/whitebox_reference.py`（未装 Whitebox 时仅打印命令并返回退出码 2；加 `--run` 才会执行）。本机可运行它验证“未安装”提示：

```powershell
python 示例/第一季/1-08/pipeline/whitebox_reference.py
```

## 3. 验收与对照

- 填洼后洼地数量应显著减少；`dem_filled` 应处处 >= 原 DEM。
- 流向像元值应在合法编码集合 1/2/4/8/16/32/64/128 内。
- 汇流累积最大值应与本机参考实现同量级（参考实现 1,550,633 像元 ≈ 155.06 km²），但**不必相同**——两种实现的平局处理、边界与 epsilon 策略不同。
- 出口点（pour point）应位于河道出口/边界处，并先用本机参考实现的出口位置（DEM 第 0 行第 1335 列，约 840.3 m）与河网/影像核对，再提取流域。
- 报告中必须写明算法（Whitebox vs 本机 Python 参考实现）、出口点、阈值与限制；不得把 155.06 km² 称为整个都江堰或岷江流域面积。

## 4. 常见错误

- 未安装却照抄命令当已运行；把本机参考实现数字标成 Whitebox 输出。
- 出口点未定义或落在内部任意像元就提取流域。
- DEM 与流向/汇流栅格分辨率或范围不一致（例如用原始 DEM 与重采样后的流向混用）。
- 填洼结果覆盖原始 DEM。
