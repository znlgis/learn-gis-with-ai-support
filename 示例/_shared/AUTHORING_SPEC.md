# 《跟着AI学GIS》示例目录编写规范

本文件是 `示例/` 下 50 集示例的统一契约。所有编写者先读本规范，再读对应视频文案的
`## 演示步骤`、`## 本期数据与许可`、`## 作业与验收`、`## AI 翻车现场`。

## 1. 目录与写入边界

```text
示例/
├─ README.md                 # 总索引（由根代理生成，不要改）
├─ requirements.txt          # 公共依赖说明
├─ _shared/                  # 公共工具与规范（只读，不要改）
├─ verify_examples.py        # 结构校验（只读）
├─ run_all.py                # 批量运行入口（只读）
├─ 第一季/1-01 ... 1-25/
└─ 第二季/2-01 ... 2-25/
```

- 每集目录名固定为集号：`示例/第一季/1-01/`、`示例/第二季/2-01/`，不加标题后缀。
- 每个编写者**只能写自己负责的集目录**；不要修改 `数据/`、`视频文案/`、根目录文件、
  `示例/_shared/`、`示例/README.md`、`示例/verify_examples.py`、`示例/run_all.py`。
- 不要创建名为 `out/`、`work/`、`webgis/`、`deploy/` 的目录（根 `.gitignore` 会忽略它们）。
  统一用 `outputs/`、`site/`、`app/`、`pipeline/`、`ops/`、`config/`、`sql/`、`tests/`。
- 不要写入个人绝对路径（`D:\...`、`C:\Users\...`）、API Key、密码、真实个人信息。
- 临时文件放在自己集目录的 `_tmp/` 并在结束前删除；不要留 `__pycache__` 之外的垃圾文件。
- 不要安装重型依赖、不要启动公网服务、不要下载大型底图/模型；优先使用本机已有栈与课程数据。
- 外部工具（Docker/PostGIS/GeoServer/QGIS GUI/ODM/Cesium 服务等）无法在本机实跑时：
  1) 提供**本机可运行**的等价实现或降级演示；
  2) 同时保留目标工具的 SQL/配置/命令/SLD/Dockerfile 等可审查产物；
  3) 在 README 与 `meta.json.unverified_external` 中如实标注“环境前提，未在本机实跑”，
     绝不把未执行的步骤写成已通过。

## 2. 每集必备文件

```text
示例/第一季/1-XX/
├─ README.md          # 必填：对应文案、运行方法、步骤对照、实测结果、产物、许可与边界
├─ run.py             # 必填：一键可复现入口（或 meta.entry 指向的主入口）
├─ meta.json          # 必填：结构化元数据（供总索引与校验读取）
├─ outputs/           # 必填：本集实际运行产物（至少 1 个非占位文件）
└─ （按需）app/ pipeline/ site/ sql/ config/ tests/ *.py *.sql *.sld ...
```

### 2.1 run.py 要求

- 必须能在**仓库根目录**直接运行：
  `python 示例/第一季/1-XX/run.py`，也支持从任意当前目录运行。
- 用 `Path(__file__).resolve()` 定位仓库根（向上找到同时含 `数据/` 与 `视频文案/` 的目录），
  或 `sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))` 后 `import demo_utils as du`。
- 读取 `数据/` 下的真实课程数据；**禁止**编造数据、复制一份假数据冒充结果。
- 只写本集目录（`outputs/` 及本集内的配置/测试产物）；不得覆盖原始数据。
- 固定随机种子（如 `random.seed(2026)` / `np.random.default_rng(2026)`），结果可复现。
- 非交互式，一次运行完成；打印清晰进度与最终摘要；运行时间尽量控制在 1–2 分钟内。
- 至少写出 `outputs/summary.json`（或等价结构化摘要），包含关键数字与校验结论。
- 关键数字应尽量与视频文案“预期输出/实测”一致；若数据或口径导致差异，必须在 README 与
  summary 中如实说明，不得硬编码凑数。
- 需要网络的功能（如 STAC 检索、CDN 页面）必须提供离线降级/缓存，不让整集因断网失败；
  外网结果要保留原始响应或摘要文件。
- 外部服务不可用时，run.py 仍应完成本机等价演示并以退出码 0 结束；外部预演脚本单独放置。

### 2.2 meta.json 字段（全部必填）

```json
{
  "episode": "1-01",
  "season": "第一季",
  "title": "GIS 到底学什么？用 AI 把 GIS 学习地图串成一条线",
  "summary": "一句话说明本示例演示什么、产出什么",
  "kind": ["data-audit", "map", "report"],
  "entry": "run.py",
  "run_command": "python 示例/第一季/1-01/run.py",
  "outputs": ["outputs/summary.json", "outputs/overview.png"],
  "data_used": ["数据/02_城市OSM/chengdu_osm.gpkg"],
  "license": ["© OpenStreetMap contributors (ODbL 1.0)", "Natural Earth（公有领域）"],
  "prerequisites": ["Python 3.12", "GDAL 3.13+"],
  "unverified_external": [],
  "steps_covered": ["步骤 1：...", "步骤 2：..."],
  "verified": true
}
```

- `title` 取视频文案一级标题 `｜` 之后的标题（不含“第 X 集视频文案｜”）。
- `entry` 为相对本集目录的入口文件；`run_command` 从仓库根执行。
- `outputs` 列出本集实际存在的全部主要产物（相对本集目录），至少包含 `outputs/summary.json`。
- `data_used` 用仓库根相对路径 `数据/...`，且路径必须真实存在。
- `unverified_external`：列出未在本机实跑的外部工具/步骤；没有则空数组 `[]`。
- `steps_covered`：覆盖的文案“演示步骤”标题（可简化，但要能对应）；选做/预演步骤也要列出。
- `verified`：只有在本机实际运行入口并成功生成 outputs 后才可为 `true`。
- `kind` 用短标签，如 `data-audit`、`map`、`report`、`webgis`、`api`、`pipeline`、`sql`、`model`、`3d`、`ops`。

### 2.3 README.md 结构（建议按此顺序）

1. 一级标题：`# 1-XX｜视频文案标题`。
2. 元信息块：对应视频文案相对链接、演示入口命令、本机实测状态、外部预演项。
3. **这一集演示什么**：对应“本期观众能带走/演示步骤”的要点，1–2 段。
4. **步骤对照表**：`文案步骤 | 本示例实现 | 产物/验证`，逐条覆盖演示步骤（含选做/环境前提）。
5. **运行方式**：依赖、命令、预计耗时、是否需要联网。
6. **实测结果**：真实运行得到的关键数字、断言/自检结果；不要只写“见输出”。
7. **产物清单**：文件 → 内容说明。
8. **数据、许可与边界**：列出实际使用的数据与署名/许可；写清已知边界（Columbus 局部坐标、
   ST_B10 是亮度温度、NDVI 为单年单景、夜光 500 m、LiDAR/无人机来源等）。
9. **外部环境与预演说明**：未实跑工具怎么预演、对应配置/脚本在哪、降级路径是什么。
10. **作业与自检**：说明本示例如何支撑“作业与验收”，给出一条自检命令/检查点。

- README 中所有仓库文件引用使用相对路径或 `数据/...` 形式；链接到视频文案用
  `../../../视频文案/...`（从集目录出发）。避免绝对路径。
- 关键数字与 `outputs/summary.json` 保持一致。

## 3. 本机可用环境（2026-12-30 实测）

- Windows + PowerShell；仓库根含 `数据/`、`视频文案/`、`示例/`。
- Python 3.12.16（OSGeo4W）：`osgeo` GDAL 3.13.4、`geopandas` 1.2.1、`shapely` 2.2.0、
  `pyproj` 3.8.0、`pandas` 3.1.2、`numpy` 2.5.5、`scipy` 1.18.1、`scikit-learn` 1.10.0、
  `statsmodels` 0.15.0、`matplotlib` 3.11.2、`Pillow` 13.0.0、`opencv` 5.1.0、`duckdb` 2.0.1
  （已装 spatial 扩展）、`networkx`、`fastapi` 0.170.6、`httpx`、`pytest` 9.2.0、`pyarrow`、`exifread`。
- 命令行：`gdalinfo`/`gdalwarp`/`gdaldem`/`ogr2ogr`/`ogrinfo`/`gdalsrsinfo`、`pdal` 2.10.0、
  `ffmpeg`/`ffprobe`、`psql` 客户端、`node` v26、`npm`、`git`。
- 浏览器：Microsoft Edge 159（本机位于 Program Files (x86) 下），优先用 `du.find_browser()` 自动查找
  Edge/Chrome（支持环境变量 `EXAMPLE_BROWSER` / `EDGE_PATH` / `CHROME_PATH`），再用
  `--headless=new --disable-gpu --no-sandbox --screenshot=... --window-size=...` 截图；找不到浏览器时跳过并如实标注。
- 中文字体：Microsoft YaHei、SimHei、Noto Sans SC 等（`du.setup_matplotlib()` 自动选）。
- **不可用/未安装**：Docker、PostgreSQL/PostGIS 服务端、GeoServer、QGIS GUI（有 `qgis_process.exe` 可试）、
  ODM、WhiteboxTools、OSMnx、libpysal/esda/mgwr、rasterio、uvicorn、folium、playwright。
  涉及这些工具的集按“本机等价实现 + 目标配置/命令 + 如实标注”处理。

## 4. 质量与体积

- 每集必须有**真实产出**：地图/图表 PNG、CSV/JSON、报告 Markdown、HTML 页面、SQL 结果、测试输出等。
  不要只写一个空壳脚本或只有 README。
- 地图/图表使用真实课程数据；图面包含标题、图例/标注、数据署名与必要边界说明。
- 每集 `outputs/` 建议控制在 **≤ 5 MB**（确有必要时最多 ≤ 10 MB）；栅格输出用 DEFLATE/LZW 压缩，
  不要复制原始大文件；网页示例只复制必要的小 GeoJSON（parks/hospitals/roads_major 等）。
- 全部示例的新增体积目标 < 100 MB。
- 每个脚本运行结束后确认 `meta.json.outputs` 中列出的文件全部存在；`python 示例/verify_examples.py --ep 1-XX`
  应通过（根代理提供）。
- 完成后在共享任务里标记 complete，并简要汇报：每集运行耗时、关键产物、外部未实跑项、任何异常。

## 5. 参考

- 根说明：`README.md`、`数据/README.md`、`数据/按集索引.md`、`视频文案/写作规范.md`
- 本集视频文案：`视频文案/第一季/<集号>_*.md` 或 `视频文案/第二季/<集号>_*.md`
- 已抽取的演示/作业/数据段落：`_tmp_plan/demo_sections/<集号>.md`（辅助阅读，以原文为准）
- 集数清单：`示例/_shared/episodes_manifest.json`
