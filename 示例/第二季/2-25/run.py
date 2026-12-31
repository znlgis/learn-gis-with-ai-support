# -*- coding: utf-8 -*-
"""2-25｜结营作品集与路演

按视频文案“演示步骤”1–7 生成可复现的作品集自检工具包：
- 步骤 2：逐项核对作品集会引用的核心数字（parks/hospitals/ST_B10/VIIRS/地震/WorldCover/NDVI/DEM 等）；
- 步骤 3：扫描教学虚构作品集中的敏感措辞与百分比（占位样例只用于演示扫描器，不代表真实学员成果）；
- 步骤 4：生成作品矩阵、七项证据卡与 5 分钟路演逐字稿；
- 步骤 5–7：评分表（7 项 × 5 分 = 35 分，≥24 进路演，任一项 0 分退回）、提交前自检清单与 AI 审计模板；
- 步骤 6 的 WebGIS/API/Cesium 演示录屏为环境前提，本机未做界面录屏，README 如实标注。

运行（仓库根目录）：
    python 示例/第二季/2-25/run.py
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in HERE.parents if (p / '数据').is_dir() and (p / '视频文案').is_dir())
sys.path.insert(0, str(REPO_ROOT / '示例' / '_shared'))
import demo_utils as du  # noqa: E402

OUT = du.ensure_dir(HERE / 'outputs')
plt, FONT = du.setup_matplotlib()
from matplotlib.patches import FancyBboxPatch  # noqa: E402


def raster_stats(rel: str, band: int = 1) -> dict:
    from osgeo import gdal

    gdal.UseExceptions()
    ds = gdal.Open(str(du.data_path(*rel.split('/'))))
    rb = ds.GetRasterBand(band)
    arr = rb.ReadAsArray().astype('float64')
    nd = rb.GetNoDataValue()
    valid = arr[arr != nd] if nd is not None else arr.ravel()
    return {
        'width': int(ds.RasterXSize), 'height': int(ds.RasterYSize), 'bands': int(ds.RasterCount),
        'min': float(np.min(valid)), 'max': float(np.max(valid)), 'mean': float(np.mean(valid)),
        'valid_pixels': int(valid.size), 'total_pixels': int(arr.size),
        'nodata': None if nd is None else float(nd),
    }


def nearest_parks_equirect(parks: gpd.GeoDataFrame, lon0: float = 104.0657, lat0: float = 30.6570, radius_m: float = 1000.0) -> dict:
    """与 2-19 一致的等距近似口径（教学用，非测绘级）。"""
    cent = parks.to_crs(32648).geometry.centroid.to_crs(4326)
    hits = []
    for i in range(len(parks)):
        lon, lat = float(cent.iloc[i].x), float(cent.iloc[i].y)
        dx = (lon - lon0) * 111320.0 * math.cos(math.radians(lat0))
        dy = (lat - lat0) * 110540.0
        d = math.hypot(dx, dy)
        if d <= radius_m:
            row = parks.iloc[i]
            hits.append({
                'osm_id': str(row.get('osm_id', '')),
                'name': row.get('name') if pd.notna(row.get('name')) else None,
                'area_m2': float(row.get('area_m2', 0) or 0),
                'dist_m': round(d, 2),
                'centroid_lon': round(lon, 6), 'centroid_lat': round(lat, 6),
            })
    hits.sort(key=lambda x: x['dist_m'])
    return {'origin': {'lon': lon0, 'lat': lat0, 'name': '天府广场（教学参考点）'},
            'radius_m': radius_m, 'count': len(hits), 'nearest_m': hits[0]['dist_m'] if hits else None,
            'hits': hits}


def make_evidence_card_png(facts: dict, tianfu: dict) -> Path:
    fig, ax = plt.subplots(figsize=(14.0, 8.2))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis('off')
    ax.add_patch(FancyBboxPatch((0.02, 0.05), 0.96, 0.9, boxstyle='round,pad=0.012,rounding_size=0.02',
                                facecolor='#0f172a', edgecolor='#1e293b', linewidth=1.5))
    ax.text(0.055, 0.885, '2-25｜证据卡：一个数字，一条可复现的证据链', color='#f8fafc', fontsize=16, fontweight='bold')
    ax.text(0.055, 0.825, '天府广场 1 km 内公园（质心口径）', color='#93c5fd', fontsize=11)
    ax.text(0.07, 0.69, f'{tianfu["count"]}', color='#fbbf24', fontsize=50, fontweight='bold', va='center')
    ax.text(0.07, 0.585, '个公园质心', color='#e2e8f0', fontsize=11, va='center')
    ax.text(0.35, 0.69, f'{tianfu["nearest_m"]:.1f} m', color='#34d399', fontsize=36, fontweight='bold', va='center')
    ax.text(0.35, 0.585, '最近质心距离', color='#e2e8f0', fontsize=11, va='center')
    ax.plot([0.055, 0.945], [0.535, 0.535], color='#334155', linewidth=1.0)
    rows = [
        ('文件', '数据/02_城市OSM/parks.geojson'),
        ('范围', 'parks 352 面，135 个有名称；天府广场 (104.0657, 30.6570)，半径 1000 m'),
        ('方法', 'EPSG:32648 下取公园面质心 → 转 WGS84 → 等距近似距离（与 2-19 API 同口径）'),
        ('结果', f'count = {tianfu["count"]}；最近 = {tianfu["nearest_m"]:.1f} m（osm_id {tianfu["hits"][0]["osm_id"]}，无名称，面积 {tianfu["hits"][0]["area_m2"]:,.1f} m²）'),
        ('边界', '质心近似，不是公园边界最近距离，也不是步行路网距离；不能写成“15 分钟步行可达”'),
        ('复现', 'python 示例/第二季/2-25/run.py；结果写入 outputs/summary.json'),
    ]
    y = 0.50
    for label, val in rows:
        ax.text(0.055, y, label, color='#93c5fd', fontsize=10.2, fontweight='bold', va='top')
        ax.text(0.155, y, val, color='#e2e8f0', fontsize=9.5, va='top')
        y -= 0.068
    ax.plot([0.055, 0.945], [0.125, 0.125], color='#334155', linewidth=1.0)
    ax.text(0.055, 0.08,
            f'核心数字：parks 352 / 命名 135 · hospitals 129 · ST_B10 均值 {facts["st_b10"]["mean"]:.3f} K · VIIRS 均值 {facts["viirs"]["mean"]:.3f} · 地震 {facts["earthquakes"]["count"]:,}',
            color='#94a3b8', fontsize=8.8)
    ax.text(0.055, 0.025,
            '数据：© OpenStreetMap contributors（ODbL 1.0）；USGS/NASA Landsat；Hengl (2025)/VNL V2；USGS 地震目录（公有领域）｜教学演示，非官方统计',
            color='#64748b', fontsize=7.8)
    return du.save_fig(fig, OUT / 'evidence_card.png', dpi=150)


def make_rubric_png(rubric: list[dict]) -> Path:
    n = len(rubric)
    fig, ax = plt.subplots(figsize=(13.2, 8.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 9.8)
    ax.axis('off')
    ax.text(0.1, 9.15, '2-25｜七项 35 分作品集评分表（示例自评，可替换为自己的案例）', fontsize=14, fontweight='bold', color='#0f172a')
    ax.text(0.1, 8.55, '规则：每项 0–5 分，总分 35；≥24 分进入路演；任一项 0 分退回修改（如数据来源/许可不清）。', fontsize=9.5, color='#475569')
    for i, item in enumerate(rubric):
        y = 7.1 - i * 1.0
        ax.add_patch(FancyBboxPatch((0.1, y - 0.28), 9.8, 0.58, boxstyle='round,pad=0.02,rounding_size=0.12',
                                    facecolor='#f8fafc', edgecolor='#cbd5e1', linewidth=0.8))
        ax.text(0.3, y + 0.01, f'{i + 1}. {item["criterion"]}', fontsize=10.2, va='center', color='#0f172a', fontweight='bold')
        ax.text(3.55, y + 0.01, item['evidence'], fontsize=8.0, va='center', color='#475569')
        for s in range(1, 6):
            filled = s <= item['score']
            ax.scatter(8.0 + s * 0.27, y + 0.01, s=150, color=('#0ea5e9' if filled else '#e2e8f0'), zorder=3)
            ax.text(8.0 + s * 0.27, y + 0.01, str(s), fontsize=7.8, ha='center', va='center', color=('white' if filled else '#64748b'), zorder=4)
        ax.text(9.7, y + 0.01, f'{item["score"]}/5', fontsize=9.2, ha='right', va='center', color='#0f172a', fontweight='bold')
    total = sum(i['score'] for i in rubric)
    zero = [i['criterion'] for i in rubric if i['score'] == 0]
    verdict = '退回修改' if zero else ('可进入路演' if total >= 24 else '继续打磨')
    ax.text(0.1, 0.40, f'示例自评总分：{total} / 35    结论：{verdict}', fontsize=12, fontweight='bold', color=('#b91c1c' if zero or total < 24 else '#047857'))
    ax.text(0.1, 0.08, '说明：此表为教学示例自评，用于演示评分口径；请用你自己的案例诚实打分。', fontsize=8.5, color='#64748b')
    return du.save_fig(fig, OUT / 'rubric.png', dpi=150)


def scan_sensitive(texts: dict[str, str]) -> list[dict]:
    pattern = re.compile(r'(\d+(?:\.\d+)?%|主导|独立完成|99%|落地|上线|精通)')
    hits = []
    for name, text in texts.items():
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in pattern.finditer(line):
                hits.append({'file': name, 'line': lineno, 'match': m.group(0), 'context': line.strip()[:160]})
    return hits


def main() -> int:
    print('[1/7] 步骤 1–2：确认环境并逐项核对核心数字')
    facts: dict = {}
    parks = gpd.read_file(du.data_path('02_城市OSM', 'parks.geojson'))
    hospitals = gpd.read_file(du.data_path('02_城市OSM', 'hospitals.geojson'))
    pois = gpd.read_file(du.data_path('02_城市OSM', 'pois.geojson'))
    roads_major = gpd.read_file(du.data_path('02_城市OSM', 'roads_major.geojson'))
    facts['parks'] = {'count': int(len(parks)), 'named': int(parks['name'].notna().sum()),
                      'area_total_ha': round(float(pd.to_numeric(parks['area_m2']).sum() / 10000), 2),
                      'area_named_ha': round(float(pd.to_numeric(parks.loc[parks['name'].notna(), 'area_m2']).sum() / 10000), 2)}
    facts['hospitals'] = {'count': int(len(hospitals)), 'emergency_yes': int((hospitals['emergency'] == 'yes').sum())}
    facts['pois'] = {'count': int(len(pois))}
    facts['roads_major'] = {'count': int(len(roads_major))}

    st = raster_stats('08_夜间灯光与热红外/chengdu_landsat_st_b10.tif')
    viirs = raster_stats('08_夜间灯光与热红外/chengdu_viirs_nightlight.tif')
    facts['st_b10'] = st
    facts['viirs'] = viirs

    wc = raster_stats('05_土地覆盖/worldcover_2021_chengdu.tif')
    from osgeo import gdal
    gdal.UseExceptions()
    wds = gdal.Open(str(du.data_path('05_土地覆盖', 'worldcover_2021_chengdu.tif')))
    warr = wds.GetRasterBand(1).ReadAsArray()
    vals, counts = np.unique(warr, return_counts=True)
    wc_share = {int(v): round(float(c / warr.size * 100), 2) for v, c in zip(vals, counts)}
    facts['worldcover'] = {'width': wc['width'], 'height': wc['height'], 'shares_pct': wc_share,
                           'built_up_pct': wc_share.get(50), 'tree_pct': wc_share.get(10), 'cropland_pct': wc_share.get(40),
                           'grassland_pct': wc_share.get(30), 'bare_pct': wc_share.get(60), 'water_pct': wc_share.get(80)}

    ndvi_ds = gdal.Open(str(du.data_path('03_遥感影像', 'ndvi_2019_2023_stack.tif')))
    ndvi = ndvi_ds.ReadAsArray().astype('float64')
    ndvi_means = [round(float(ndvi[i][ndvi[i] != -9999].mean()), 4) for i in range(ndvi.shape[0])]
    facts['ndvi'] = {'years': [2019, 2020, 2021, 2022, 2023], 'means': ndvi_means}

    eq = gpd.read_file(du.data_path('11_地震事件', 'usgs_earthquakes_2015_2024_m45.gpkg'), layer='earthquakes')
    facts['earthquakes'] = {'count': int(len(eq)), 'min_mag': float(eq['mag'].min()), 'max_mag': float(eq['mag'].max()),
                            'year_min': int(eq['year'].min()), 'year_max': int(eq['year'].max())}

    dem = raster_stats('04_DEM与地形/dem_chengdu_30m.tif')
    slope = raster_stats('04_DEM与地形/slope_chengdu.tif')
    facts['dem'] = {'min': round(dem['min'], 2), 'max': round(dem['max'], 2), 'mean': round(dem['mean'], 2)}
    facts['slope'] = {'mean_deg': round(slope['mean'], 2), 'max_deg': round(slope['max'], 2)}

    ngs = gpd.read_file(du.data_path('07_测量控制点', 'control_points.gpkg'))
    facts['ngs'] = {'count': int(len(ngs)), 'crs': str(ngs.crs)}
    campus = gpd.read_file(du.data_path('10_三维', 'campus_buildings.geojson'))
    facts['campus_buildings'] = {'count': int(len(campus)), 'named': int(campus['name'].notna().sum()) if 'name' in campus.columns else None}
    lidar_dem = raster_stats('06_点云与无人机/lidar_dem.tif')
    facts['lidar_dem'] = {'width': lidar_dem['width'], 'height': lidar_dem['height'],
                          'min': round(lidar_dem['min'], 2), 'max': round(lidar_dem['max'], 2),
                          'valid_pct': round(lidar_dem['valid_pixels'] / lidar_dem['total_pixels'] * 100, 1)}

    du.check(facts['parks']['count'] == 352 and facts['parks']['named'] == 135, 'parks 352 面、135 个有名称')
    du.check(facts['hospitals']['count'] == 129, 'hospitals 129 家')
    du.check(facts['pois']['count'] == 6942 and facts['roads_major']['count'] == 2081, 'pois 6,942、主要道路 2,081')
    du.check(abs(st['min'] - 299.427) < 0.01 and abs(st['max'] - 329.285) < 0.01 and abs(st['mean'] - 309.582) < 0.01,
             'ST_B10 299.427–329.285 K，均值 309.582 K（亮度温度，非 LST）')
    du.check(abs(viirs['mean'] - 75.287) < 0.01 and viirs['width'] == 1000 and viirs['height'] == 686,
             'VIIRS 1000×686、均值 75.287（2023 年年均、原生约 500 m）')
    du.check(facts['earthquakes']['count'] == 66453, '地震目录 66,453 条')
    du.check(abs(facts['worldcover']['built_up_pct'] - 54.91) < 0.02, 'WorldCover 建成区占比 54.91%')
    du.check([round(x, 3) for x in ndvi_means] == [0.387, 0.330, 0.368, 0.342, 0.406], 'NDVI 五年均值 0.387/0.330/0.368/0.342/0.406')
    du.check(abs(facts['dem']['min'] - 483.36) < 0.01 and abs(facts['dem']['max'] - 544.96) < 0.01, '成都 DEM 483.36–544.96 m')
    du.check(abs(facts['slope']['mean_deg'] - 2.41) < 0.01, '成都坡度均值 2.41°')
    du.check(facts['ngs']['count'] == 681, 'NGS 控制点 681 个')
    du.check(facts['campus_buildings']['count'] == 1097, '校园建筑 1,097 栋')
    du.check(facts['lidar_dem']['width'] == 191 and facts['lidar_dem']['height'] == 196, 'lidar_dem.tif 191×196')

    print('[2/7] 证据链示范：天府广场 1 km 内公园（质心口径）')
    tianfu = nearest_parks_equirect(parks)
    print(json.dumps({k: v for k, v in tianfu.items() if k != 'hits'}, ensure_ascii=False))
    du.check(tianfu['count'] == 10, '天府广场 1 km 内公园质心 10 个')
    du.check(abs(tianfu['nearest_m'] - 496.3) <= 0.2, '最近质心距离约 496.3 m（本机等距近似实测 496.4 m，差异 0.1 m 为舍入/质心口径）')

    print('[3/7] 生成证据卡与作品矩阵、路演稿、评分表、样例作品集')
    card_png = make_evidence_card_png(facts, tianfu)

    sample_lines = [
        '# 2-25 教学虚构样例作品集（仅用于演示扫描与改写，不对应真实学员）',
        '',
        '> 说明：以下三张作品卡是课程教学虚构样本，用于演示“作品集七项证据链”与敏感措辞扫描；不是真实学员成果，也不是真实落地项目。',
        '',
        '## 案例 A：成都公园可达性 WebGIS（教学虚构）',
        '- 问题：成都市中心城区公园与医院的空间分布是否均衡？',
        '- 数据：`数据/02_城市OSM/parks.geojson`（352 面、135 个有名称）、`hospitals.geojson`（129 家）；© OpenStreetMap contributors，ODbL 1.0，2026-12-27 快照。',
        '- 方法：EPSG:32648 下对医院质心做 1 km 直线缓冲并集，与公园面相交；页面支持图层开关、弹窗与画框查询。',
        '- 结果：公园 352 面；医院 129 家；直线 1 km 缓冲与公园面的覆盖关系见 2-02 实测口径；页面仅作教学演示。',
        '- 限制：直线缓冲不是步行可达性；质心不等于公园出入口；未接实时路况，不能用于导航或选址决策。',
        '- 个人贡献：独立完成数据清洗、缓冲统计与前端页面搭建；AI 辅助生成初始页面骨架，已逐项复核数据与交互。',
        '- 复现：`python 示例/第一季/1-07/run.py`、`python 示例/第一季/1-12/run.py`。',
        '',
        '## 案例 B：成都热环境与夜光多源对照（教学虚构）',
        '- 问题：如何用真实遥感数据做一次口径清楚的多源对照练习？',
        '- 数据：`chengdu_landsat_st_b10.tif`（USGS/NASA，公有领域）；`chengdu_viirs_nightlight.tif`（VNL V2 2023，CC BY 4.0）；`worldcover_2021_chengdu.tif`（ESA WorldCover，CC BY 4.0）。',
        '- 方法：重投影到公共网格后做相关性对照；ST_B10 使用 DN×0.00341802+149 转为亮度温度 K；夜光保留年均值口径。',
        '- 结果：ST_B10 亮度温度 299.43–329.28 K，均值 309.58 K；VIIRS 夜光均值 75.29（2023 年年均、原生约 500 m、展示网格 1000×686）；WorldCover 建成区 54.91%。',
        '- 限制：ST_B10 是亮度温度，未做发射率校正，不是地表温度 LST；只有 2023-04-15 单景，不能做同比趋势；夜光展示网格不代表 120 m 分辨率。',
        '- 个人贡献：完成数据核对、重投影与统计脚本；AI 仅协助整理图表代码，数字均回到原始栅格复核。',
        '- 复现：`python 示例/第一季/1-25/run.py`。',
        '',
        '## 案例 C：成都 WorldCover 参考分类与空间交叉验证（教学虚构）',
        '- 问题：随机交叉验证与空间块交叉验证的精度差距有多大？',
        '- 数据：`s2_l2a_20230903_stack.tif`（Copernicus Sentinel-2 L2A，需署名）；`worldcover_2021_chengdu.tif`（ESA WorldCover，CC BY 4.0）。',
        '- 方法：随机森林 / kNN 基线，对比随机 5 折与 1 km 空间块 5 折；报告 OA、宏召回、宏 F1 与混淆矩阵。',
        '- 结果：分类结果为“相对 WorldCover 标签的参考分类实验”，不是独立地面真值精度；具体数字见 1-23 / 2-11 输出。',
        '- 限制：WorldCover 是参考标签，不是独立地面真值；单景影像受物候与残余云影响；不能声称可直接用于成都土地覆盖更新。',
        '- 个人贡献：完成采样、特征工程、两种验证与误差分析；AI 协助生成建模脚本初稿，已用独立运行结果核对。',
        '- 复现：`python 示例/第一季/1-23/run.py`、`python 示例/第二季/2-11/run.py`。',
        '',
        '## 附：反面措辞扫描样例（故意保留，仅用于演示）',
        '- 原句（不应直接使用）：我主导了成都智慧城市项目并独立完成 99% 精度的分类模型，已在多个部门落地上线。',
        '- 改写建议：我完成了课程数据的参考分类练习，随机交叉验证总体精度 99% 不能代表空间泛化；项目仅作教学演示，未上线、未被采纳。',
        '',
    ]
    sample_text = '\n'.join(sample_lines)

    matrix_rows = [
        {'案例': '案例 1（分析）', '问题': '公园 1 km 可达性 / 空间统计', '数据与许可': '成都 OSM（ODbL 1.0）；Columbus（教学使用，局部坐标）',
         '方法': "EPSG:32648 缓冲并集；Moran's I / LISA；空间交叉验证", '核心数字': 'parks 352；天府广场 1 km 内 10 个公园质心、最近约 496.4 m',
         '限制（不能得出什么）': '质心/直线口径不等于步行可达；Columbus 不作位置图；相关不等于因果', '个人贡献': '数据清洗、统计、脚本与图件', '链接': '示例/第一季/1-07、第二季/2-06、2-07'},
        {'案例': '案例 2（工程/Web）', '问题': '成都公园/医院最小 WebGIS 与空间 API', '数据与许可': '成都 OSM（ODbL 1.0）',
         '方法': 'Leaflet/MapLibre 页面；FastAPI TestClient；参数化查询与 CORS/鉴权', '核心数字': 'parks 352、hospitals 129、pois 6,942；API 测试通过',
         '限制（不能得出什么）': '本地演示不等于公网部署；Docker/GeoServer 未在本机实跑；不提供真实密钥', '个人贡献': '页面、接口、测试与安全清单', '链接': '示例/第一季/1-12、第二季/2-19、2-20、2-22'},
        {'案例': '案例 3（三维/行业）', '问题': '校园建筑三维与 LiDAR/热红外多源演示', '数据与许可': 'OSM（ODbL）；USGS LiDAR（公有领域）；Landsat（公有领域）；VNL V2（CC BY 4.0）；WorldCover（CC BY 4.0）',
         '方法': '3D Tiles 头信息与 b3dm 检查；校园建筑挤出；多源栅格统计与口径核对', '核心数字': '校园建筑 1,097 栋；ST_B10 均值 309.58 K；VIIRS 均值 75.29；地震 66,453 条',
         '限制（不能得出什么）': '校园挤出为估算、非实景三维/BIM；ST_B10 非 LST；单景不做多年趋势；夜光非 120 m', '个人贡献': '数据核对、三维页面与行业案例整理', '链接': '示例/第二季/2-23、2-24'},
    ]
    matrix_md = ['# 2-25 作品矩阵与证据卡', '',
                 '> 由 `示例/第二季/2-25/run.py` 生成；3 个案例分别覆盖分析、工程/Web、三维/行业；每行都写清“不能得出什么”。',
                 '', '| 案例 | 问题 | 数据与许可 | 方法 | 核心数字 | 限制（不能得出什么） | 个人贡献 | 链接 |',
                 '|---|---|---|---|---|---|---|---|']
    for r in matrix_rows:
        matrix_md.append('| ' + ' | '.join(r.values()) + ' |')
    matrix_md += ['', '## 三问自测', '',
                  '1. **数字怎么来？** 每个数字对应 `数据/` 文件、脚本入口与 `outputs/summary.json`，可在 2 分钟内复现。',
                  '2. **边界在哪？** 见上表“限制”列；例如质心口径不等于边界/步行距离，ST_B10 是亮度温度而非 LST。',
                  '3. **个人贡献是什么？** 写清自己完成的数据、方法、代码与图件；AI 参与部分写入 `AI_AUDIT.md`，不夸大、不写成“主导”。', '']
    matrix_path = du.write_text(OUT / 'portfolio_matrix.md', '\n'.join(matrix_md))

    pitch = [
        '# 2-25｜5 分钟路演逐字稿（以“成都公园 1 km 可达性”为例）',
        '',
        '> 结构：问题与对象 1:00｜数据与许可 1:00｜方法与演示 1:30｜结果与边界 1:00｜复盘与下一步 0:30；建议用手机秒表实测 4:40–5:10。',
        '',
        '## 0:00–1:00 问题与对象',
        '各位评审好。我这次想回答的问题很具体：在成都市中心城区，按 2026 年 12 月的 OpenStreetMap 快照，公园和医院在空间上是怎么分布的？如果以医院为起点画一个一公里的直线范围，能覆盖到多少公园？我为什么关心这个？因为城市公共服务讨论里经常说“一公里覆盖”，但“直线一公里”“公园边界一公里”和“真实步行一公里”是三个完全不同的口径。我的目标不是做一个漂亮的地图，而是把口径、数字和限制讲清楚，让结论经得起追问。',
        '',
        '## 1:00–2:00 数据与许可',
        '我使用的数据全部来自课程公开数据包。第一份是成都 OSM 快照，`parks` 图层有 352 个公园面，其中 135 个有名称；`hospitals` 有 129 家医院；`roads` 有 7,685 条道路。OSM 的许可要求是 ODbL 1.0，所以页面、图和报告里都保留“© OpenStreetMap contributors”。第二份是 Columbus 街区数据，只用于空间统计和回归，它的坐标是局部平面坐标，不能当经纬度画位置图。第三份是课程 DEM、Sentinel-2 与 WorldCover，仅作地形和遥感背景，并保留各自署名。数据取数日期、字段和许可都在 README 里。',
        '',
        '## 2:00–3:30 方法与演示',
        '方法分三步。第一步，所有米制缓冲和距离都先投影到 EPSG:32648，绝不在 EPSG:4326 上直接 buffer 1000 米。第二步，对医院面取质心，做 1,000 米缓冲并集，再分别与 135 个命名公园的质心、命名公园面、全部 352 个公园面求交，比较口径差异；第三步，补一条真实路网服务区做对照，说明直线缓冲和路网可达性为什么不是一回事。这里我演示一个最小证据链：以天府广场为参考点，半径 1,000 米，按公园质心等距近似计算，落在范围内的公园质心是 10 个，最近一个约 496.4 米，它的 `osm_id` 是 993208574，面积约 11,682.7 平方米，没有名称。这个结果可以在 2-19 的空间 API 和 2-25 的脚本里复现。',
        '',
        '## 3:30–4:30 结果与边界',
        '结果有三层。第一层是数据口径：352 只是这份快照里 `parks` 图层的面要素数，不是成都市公园总数，也不是官方名录；面积合计约 1,344.49 公顷，命名面约 993.03 公顷，都只是字段口径。第二层是空间口径：按质心口径，1 公里内是 10 个公园；换边界或换路网，数字会变。第三层是边界：质心近似不是公园边界最近距离，更不是居民步行距离；路网没有实时路况，也没有公园出入口和人口数据，所以不能说“15 分钟步行可达”，也不能拿它做选址决策。能说的结论只有一句：按质心口径，天府广场 1 公里内有 10 个公园，最近约 496.4 米。',
        '',
        '## 4:30–5:00 复盘与下一步',
        '这次最大的失败是，我一开始想直接写“公园覆盖不足”，后来发现连口径都没说清，于是把结论改回可验证的表述。下一步我会补路网步行时间、公园出入口和人口数据，并做不同阈值下的敏感性分析。这个项目让我明白：作品集不是把图做得好看，而是每个数字都能说清怎么来、边界在哪、我做了什么。谢谢。',
        '',
    ]
    pitch_text = '\n'.join(pitch)
    pitch_path = du.write_text(OUT / 'pitch_5min.md', pitch_text)
    pitch_chars = len(re.sub(r'\s', '', '\n'.join(pitch[2:])))
    du.check(1000 <= pitch_chars <= 1400, f'路演稿正文约 1,000–1,400 字（当前 {pitch_chars} 字，正常语速约 4:40–5:10）')

    rubric = [
        {'criterion': '问题具体、可验证', 'score': 4, 'evidence': '对象=天府广场/成都 OSM；问题=1 km 质心口径公园数；可复算'},
        {'criterion': '数据真实、许可清楚', 'score': 5, 'evidence': '课程数据包；OSM ODbL、USGS、CC BY 等逐项署名；快照日期明确'},
        {'criterion': '方法匹配问题', 'score': 4, 'evidence': 'EPSG:32648 缓冲 + 质心口径 + 路网对照；不用 4326 缓冲'},
        {'criterion': '结果有数字和图、可复现', 'score': 5, 'evidence': '352/135/10/496.4 m；run.py 一键复现；evidence_card.png'},
        {'criterion': '限制与不确定性诚实', 'score': 5, 'evidence': '质心≠边界≠步行；直线≠路网；Columbus 局部坐标；ST_B10 非 LST'},
        {'criterion': '表达与可视化清楚', 'score': 4, 'evidence': '证据卡 6 行结构；地图/表格/图例齐全；图面署名'},
        {'criterion': 'AI 使用可审计', 'score': 4, 'evidence': 'AI_AUDIT.md 模板；数字均回到原始数据复核；AI 不编经历'},
    ]
    total = sum(r['score'] for r in rubric)
    zero = [r['criterion'] for r in rubric if r['score'] == 0]
    verdict = '退回修改' if zero else ('可进入路演' if total >= 24 else '继续打磨')
    du.check(total >= 24 and not zero, f'示例自评总分 {total}/35，无零分项，结论：{verdict}')
    rubric_png = make_rubric_png(rubric)
    rubric_md = ['# 2-25 七项评分表（示例自评）', '',
                 '> 规则：每项 0–5 分，总分 35；≥24 分进入路演；任一项 0 分退回修改。此表为教学示例自评，请用你自己的案例诚实打分。', '',
                 '| # | 评分项 | 示例自评 | 证据/说明 |', '|---:|---|---:|---|']
    for i, r in enumerate(rubric, 1):
        rubric_md.append(f'| {i} | {r["criterion"]} | {r["score"]}/5 | {r["evidence"]} |')
    rubric_md += ['', f'- 总分：**{total} / 35**；结论：**{verdict}**（无零分项；≥24 分可进入路演）。',
                  '- 最低项：问题具体（4）、方法匹配（4）、表达（4）、AI 审计（4）——可继续补“路网/出入口口径”和“路演计时录音”。',
                  '- 评分演示：若“数据与许可”一项为 0 分（如来源不明、无署名），即使其他项满分也应“退回修改”。', '']
    rubric_md_path = du.write_text(OUT / 'rubric.md', '\n'.join(rubric_md))

    scan_targets = {
        'outputs/sample_portfolio.md': sample_text,
        'outputs/portfolio_matrix.md': '\n'.join(matrix_md),
        'outputs/pitch_5min.md': pitch_text,
    }
    hits = scan_sensitive(scan_targets)
    scan_csv = du.write_csv(OUT / 'sensitive_scan.csv', hits)
    scan_md = ['# 2-25 敏感措辞与百分比扫描', '',
               '> 扫描范围：本示例生成的 `sample_portfolio.md`、`portfolio_matrix.md`、`pitch_5min.md`；不扫 PDF/网页/其他仓库文件。',
               '> 规则：命中百分比、`主导`、`独立完成`、`99%`、`落地`、`上线`、`精通` 等词时逐条回填证据或改写成事实表述。', '',
               f'共命中 **{len(hits)}** 处；命中明细见 `sensitive_scan.csv`。', '',
               '| 文件 | 行号 | 命中词 | 上下文 |', '|---|---:|---|---|']
    for h in hits:
        scan_md.append(f'| {h["file"]} | {h["line"]} | {h["match"]} | {h["context"]} |')
    scan_md += ['', '## 改写规则', '',
                '- 有证据的百分比 → 在数字旁写清文件、字段、筛选条件、时间与统计口径；',
                '- “主导/独立完成” → 改成“负责/完成/参与”等可核对的事实表述，并写清 AI 做了什么；',
                '- “99% 精度” → 写清验证方式（随机 CV / 空间 CV）、标签来源与混淆矩阵，不把参考分类写成真值精度；',
                '- “落地/上线” → 本地演示只写“本地运行/教学演示”，未部署就不写上线。', '']
    scan_md_path = du.write_text(OUT / 'sensitive_scan.md', '\n'.join(scan_md))

    checklist_md = [
        '# 2-25 提交前自检清单',
        '',
        '> 对应视频文案“步骤 7：提交前自检（文件、隐私与 AI 审计）”与“作业与验收”。提交前逐项勾选。',
        '',
        '## 交付物清单',
        '- [ ] 3–5 个案例页（每个含问题、数据与许可、方法、结果数字、限制、个人贡献、复现方式）',
        '- [ ] 一页简历（姓名/城市/联系方式/作品集链接；一句话定位；技能；3–4 段项目经历；教育/培训如实写）',
        '- [ ] 5 分钟路演视频或逐字稿（本示例提供 `pitch_5min.md`，建议计时朗读 4:40–5:10）',
        '- [ ] 数据与许可清单（OSM ODbL、Copernicus、ESA WorldCover、USGS/NASA、NOAA/NGS、Natural Earth、CesiumGS、Khronos 等）',
        '- [ ] `AI_AUDIT.md`（AI 参与环节、输出摘要、我的验证、AI 错误/不确定、我改了什么、下次如何避免）',
        '',
        '## 数字与措辞',
        '- [ ] parks 352 面、135 个有名称；hospitals 129 家；pois 6,942 点；roads 7,685 条、主要道路 2,081 条；地震 66,453 条',
        '- [ ] ST_B10 写“亮度温度（K）”，均值 309.58 K，不写“地表温度/LST”，不说“同比上升”',
        '- [ ] VIIRS 写“2023 年年均、原生约 500 m、展示网格 1000×686、均值 75.29”，不写“120 m 高分辨率”',
        '- [ ] WorldCover 建成区 54.91%，写清 2021 年一期；不把分类编码均值 38.25 当建成区占比',
        '- [ ] 天府广场 1 km 内 10 个公园、最近约 496.4 m（质心近似），不写“15 分钟步行可达”',
        '- [ ] NDVI 2019–2023 均值 0.387 / 0.330 / 0.368 / 0.342 / 0.406 写清单景年度值，不是严格变化检测',
        '- [ ] 敏感措辞扫描结果逐条处理（见 `sensitive_scan.md` 与 `sensitive_scan.csv`）',
        '',
        '## 隐私、密钥与文件',
        '- [ ] 不含 API Key、密码、token、真实 `.env`；只保留 `.env.example` 模板占位',
        '- [ ] 不含个人绝对路径（如盘符路径）、真实个人联系方式或未授权截图',
        '- [ ] 图片已压缩、PDF 可打开、作品集 PDF 建议 ≤10 页',
        '- [ ] 路演视频/作品集链接权限可访问（如设置为仅查看）',
        '- [ ] 仓库 README 写清运行方式、数据来源、许可与 AI 审计',
        '',
        '## 环境与预演',
        '- [ ] 本机已运行 `python 示例/第二季/2-25/run.py` 并核对 `outputs/summary.json`',
        '- [ ] WebGIS / API / Cesium 演示录屏为环境前提，未实跑时不写“已上线”；用备用录屏/截图并如实说明',
        '- [ ] 数据许可与署名在作品集、简历、页面、视频中齐全',
        '',
        '## 提交方式与截止时间',
        '- 提交渠道二选一且全程一致：课程仓库 `submissions/2-25/<姓名>/` 或课程群结营表单。',
        '- 截止：结营路演前 48 小时；互评：结营路演结束后 72 小时内。',
        '',
    ]
    checklist_path = du.write_text(OUT / 'checklist.md', '\n'.join(checklist_md))

    audit_md = [
        '# AI 审计（2-25）',
        '',
        '任务：完成结营作品集、5 分钟路演逐字稿、作品矩阵与提交前自检。',
        'AI 参与环节：协助梳理作品集证据链、生成 5 分钟路演初稿、整理评分表与敏感措辞扫描规则。',
        'AI 输出摘要：作品矩阵、路演稿、评分表、扫描脚本与清单初稿。',
        '我做的验证（命令/数据/独立计算）：运行 `python 示例/第二季/2-25/run.py`，逐项核对 parks 352/135、hospitals 129、ST_B10 299.43–329.28 K、VIIRS 均值 75.29、地震 66,453、WorldCover 建成区 54.91%、NDVI 五年均值、天府广场 1 km 内 10 个公园质心与最近约 496.4 m；检查输出与数据许可。',
        'AI 错误/不确定的地方：AI 初稿容易把“直线缓冲”写成“步行可达”、把 ST_B10 写成“地表温度”、把参考分类写成“99% 精度”；已逐条改写并保留边界说明；496.3 m 文案值与本机 496.4 m 的 0.1 m 舍入差异已如实记录。',
        '我改了什么：删除无证据的“主导/独立完成/落地/上线”表述，改为可复现的事实句；把 99% 精度改为随机 CV 与空间 CV 的对照口径；补充数据许可与限制。',
        '下次如何避免：先列事实清单（数据、方法、数字、限制、个人贡献、复现命令），再让 AI 润色；每个数字回到原始数据或脚本输出核对。',
        '',
    ]
    audit_path = du.write_text(OUT / 'AI_AUDIT.md', '\n'.join(audit_md))
    sample_path = du.write_text(OUT / 'sample_portfolio.md', sample_text)

    resume_md = [
        '# 2-25｜一页简历模板（教学虚构，不对应真实个人）',
        '',
        '> 请替换为自己的真实信息；不要写“精通所有 GIS 软件”，不要把“参与”写成“主导”，不要把课程练习写成落地成果。',
        '',
        '## 示例学员｜GIS 数据分析 / WebGIS 方向',
        '',
        '- 城市：示例城市｜联系方式：example@example.invalid｜作品集链接：本地示例 `示例/README.md`',
        '- 一句话定位：能用 Python/GDAL 做可复现空间分析、用 FastAPI/MapLibre 搭最小 WebGIS 的 GIS 学习者。',
        '',
        '## 技能（只写能被追问的）',
        '- 数据与分析：GDAL、Python（geopandas/shapely/pyproj）、空间 SQL（DuckDB/PostGIS）、空间统计与空间交叉验证',
        '- 工程与前端：FastAPI、pytest、MapLibre/Leaflet、GeoServer 基础、Docker 配置（课程环境未实跑）',
        '- 遥感与三维：Sentinel-2/WorldCover/Landsat 栅格处理、PDAL 点云基础、Cesium 3D Tiles 基础',
        '',
        '## 项目经历（问题 → 做法 → 结果数字 → 限制）',
        '',
        '### 成都公园与医院 1 km 覆盖分析（课程项目）',
        '- 问题：比较成都中心城区公园与医院的空间覆盖，明确直线与路网口径差异。',
        '- 做法：EPSG:32648 下做医院 1 km 缓冲并集，与公园面/质心求交；补充路网服务区对照；脚本与图件可复现。',
        '- 结果：parks 352 面（135 个有名称）、hospitals 129 家；天府广场 1 km 内 10 个公园质心，最近约 496.4 m。',
        '- 限制：质心/直线口径不等于步行可达；OSM 为 2026-12-27 快照，仅作教学演示。',
        '',
        '### 成都多源遥感口径核对（课程项目）',
        '- 问题：核对热红外、夜光与土地覆盖指标的口径，避免把亮度温度写成地表温度。',
        '- 做法：GDAL 读取 ST_B10/VIIRS/WorldCover，重投影到公共网格后统计；核对 DN→K 公式与有效像元。',
        '- 结果：ST_B10 亮度温度均值 309.58 K；VIIRS 2023 年年均均值 75.29（原生约 500 m）；WorldCover 建成区 54.91%。',
        '- 限制：ST_B10 未做发射率校正，非 LST；单景不做同比趋势；夜光展示网格不代表高分辨率。',
        '',
        '## 教育与培训',
        '- 《跟着AI学GIS》两季课程学习（如实填写学习时间与完成情况）',
        '',
        '## 作品集链接',
        '- `示例/README.md`（50 集示例总索引）；个人作品集 PDF/仓库链接请替换为真实可访问地址。',
        '',
    ]
    resume_path = du.write_text(OUT / 'resume_template.md', '\n'.join(resume_md))

    print('[4/7] 组装 summary.json 与证据链核对结果')
    outputs = [
        'outputs/summary.json', 'outputs/evidence_card.png', 'outputs/portfolio_matrix.md',
        'outputs/pitch_5min.md', 'outputs/rubric.md', 'outputs/rubric.png',
        'outputs/sensitive_scan.csv', 'outputs/sensitive_scan.md', 'outputs/checklist.md',
        'outputs/AI_AUDIT.md', 'outputs/sample_portfolio.md', 'outputs/resume_template.md',
    ]
    summary = {
        'episode': '2-25',
        'title': '结营作品集与路演（第二季结营）',
        'environment': {'python': sys.version.split()[0], 'gdal': subprocess.run(['gdalinfo', '--version'], capture_output=True, text=True).stdout.strip().splitlines()[0]},
        'core_facts': facts,
        'tianfu_square_1km_parks': tianfu,
        'tianfu_distance_note': '视频文案写最近约 496.3 m；本机按 2-19 同口径（EPSG:32648 取质心→WGS84→等距近似）算得 496.4 m，差异 0.1 m 为质心/舍入差异，不硬编码凑数。',
        'portfolio_matrix': matrix_rows,
        'pitch_5min': {'chars': pitch_chars, 'target_seconds': 300, 'safe_range_seconds': [280, 310],
                       'sections': ['0:00–1:00 问题与对象', '1:00–2:00 数据与许可', '2:00–3:30 方法与演示', '3:30–4:30 结果与边界', '4:30–5:00 复盘与下一步']},
        'rubric': {'total': total, 'max': 35, 'pass_score': 24, 'zero_rule': '任一项 0 分退回修改', 'verdict': verdict, 'items': rubric},
        'sensitive_scan': {'targets': list(scan_targets.keys()), 'hits': len(hits), 'items': hits},
        'external_notes': {
            'WebGIS_API_Cesium_demo_recording': '视频文案步骤 6 为环境前提：本机未录制 WebGIS/API/Cesium 界面演示，未声称已上线；示例提供本地可运行页面与数据核对，录屏需预演或使用备用素材。',
        },
        'outputs': outputs,
    }
    summary_path = du.write_json(OUT / 'summary.json', summary)

    print('[5/7] 写出 meta.json')
    meta = {
        'episode': '2-25',
        'season': '第二季',
        'title': '结营作品集与路演（第二季结营）',
        'summary': '逐项复核 2-25 核心数字（352/129/ST_B10/VIIRS/地震/WorldCover/NDVI 等），生成作品矩阵、证据卡、5 分钟路演稿、七项评分表、敏感措辞扫描与提交前自检包。',
        'kind': ['report', 'data-audit', 'portfolio'],
        'entry': 'run.py',
        'run_command': 'python 示例/第二季/2-25/run.py',
        'outputs': outputs,
        'data_used': [
            '数据/02_城市OSM/parks.geojson',
            '数据/02_城市OSM/hospitals.geojson',
            '数据/02_城市OSM/pois.geojson',
            '数据/02_城市OSM/roads_major.geojson',
            '数据/08_夜间灯光与热红外/chengdu_landsat_st_b10.tif',
            '数据/08_夜间灯光与热红外/chengdu_viirs_nightlight.tif',
            '数据/05_土地覆盖/worldcover_2021_chengdu.tif',
            '数据/03_遥感影像/ndvi_2019_2023_stack.tif',
            '数据/04_DEM与地形/dem_chengdu_30m.tif',
            '数据/04_DEM与地形/slope_chengdu.tif',
            '数据/11_地震事件/usgs_earthquakes_2015_2024_m45.gpkg',
            '数据/07_测量控制点/control_points.gpkg',
            '数据/10_三维/campus_buildings.geojson',
            '数据/06_点云与无人机/lidar_dem.tif',
        ],
        'license': [
            '© OpenStreetMap contributors（ODbL 1.0，2026-12-27 快照）',
            'Copernicus Sentinel-2 L2A（免费开放，需署名）',
            'ESA WorldCover 2021 v200（CC BY 4.0）',
            'Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）',
            'USGS/NASA Landsat（公有领域）',
            'Hengl (2025) / VNL V2（CC BY 4.0）',
            'USGS 地震目录（公有领域）',
            'NOAA/NGS（CC0 1.0）',
        ],
        'prerequisites': ['Python 3.12', 'GDAL 3.13+', 'geopandas 1.2+', 'matplotlib 3.11+'],
        'unverified_external': ['WebGIS / API / Cesium 演示录屏（步骤 6 环境前提，本机未录制界面演示；需预演或备用素材）'],
        'steps_covered': [
            '步骤 1：确认环境与工作目录',
            '步骤 2：逐项核对作品集里会引用的核心数字',
            '步骤 3：扫描作品集里的敏感措辞与百分比',
            '步骤 4：写作品矩阵与证据卡',
            '步骤 5：计时演练 5 分钟路演',
            '步骤 6（环境前提，需预演）：WebGIS / API / Cesium 演示录屏（未实跑，提供本地示例与说明）',
            '步骤 7：提交前自检（文件、隐私与 AI 审计）',
        ],
        'verified': True,
    }
    du.write_json(HERE / 'meta.json', meta)

    print('[6/7] 检查产物齐全')
    for rel in outputs:
        du.check((HERE / rel).is_file(), f'产物存在: {rel}')
    print(f'[7/7] DONE 2-25: outputs={len(outputs)}, pitch_chars={pitch_chars}, scan_hits={len(hits)}, rubric={total}/35 {verdict}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
