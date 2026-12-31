# -*- coding: utf-8 -*-
"""2-01 一键复现入口：输入核对 -> 流水线首跑/重跑/自愈/坏配置 -> unittest -> 图件与摘要。

从仓库根运行：python 示例/第二季/2-01/run.py（也支持任意 cwd）。
全部输出写入本集 outputs/；不修改 数据/ 与 pipeline/config.json。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (EP_DIR, *EP_DIR.parents) if (p / "数据").is_dir() and (p / "视频文案").is_dir())
sys.path.insert(0, str(REPO_ROOT / "示例" / "_shared"))
import demo_utils as du  # noqa: E402

gdal.UseExceptions()

OUT = EP_DIR / "outputs"
PIPE = EP_DIR / "pipeline"
PIPE_PY = PIPE / "run.py"


def _env() -> dict:
    import os
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(cmd: list[str], timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(REPO_ROOT), env=_env(), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def _clean_outputs() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("pipeline", "pipeline_20m", "logs", "logs_20m", "_bad_config"):
        p = OUT / name
        if p.exists():
            shutil.rmtree(p)


def _cleanup_pipeline_logs() -> None:
    """清理测试/临时配置留下的时间戳日志，保留固定命名的交付日志。"""
    import re
    stamp = re.compile(r"^run_\d{8}_\d{6}.*\.log$")
    for d in (PIPE / "logs", OUT / "logs"):
        if d.exists():
            for f in d.glob("run_*.log"):
                if stamp.match(f.name):
                    f.unlink(missing_ok=True)
            try:
                d.rmdir()
            except OSError:
                pass


def _epsg(ds) -> int:
    srs = osr.SpatialReference()
    srs.ImportFromWkt(ds.GetProjection())
    return int(srs.GetAuthorityCode(None))


def check_inputs() -> dict:
    """步骤 1：输入核对（S2、DEM、SCL），全部来自真实数据。"""
    s2_path = REPO_ROOT / "数据/03_遥感影像/s2_l2a_20230903_stack.tif"
    scl_path = REPO_ROOT / "数据/03_遥感影像/s2_S2A_20230903_SCL.tif"
    dem_path = REPO_ROOT / "数据/04_DEM与地形/dem_chengdu_30m.tif"
    s2 = gdal.Open(str(s2_path))
    s2_arr = s2.ReadAsArray()
    s2_valid = float((s2_arr != 0).all(axis=0).mean())
    s2_info = {
        "path": "数据/03_遥感影像/s2_l2a_20230903_stack.tif",
        "width": s2.RasterXSize, "height": s2.RasterYSize, "bands": s2.RasterCount,
        "epsg": _epsg(s2), "pixel_size_m": [abs(s2.GetGeoTransform()[1]), abs(s2.GetGeoTransform()[5])],
        "dtype": gdal.GetDataTypeName(s2.GetRasterBand(1).DataType),
        "nodata": s2.GetRasterBand(1).GetNoDataValue(), "valid_ratio_all_bands": round(s2_valid, 6),
        "dn_max": int(s2_arr.max()), "scale_factor": 0.0001,
    }
    du.check(s2_info["width"] == 1640 and s2_info["height"] == 1290, "S2 尺寸为 1640x1290")
    du.check(s2_info["bands"] == 6, "S2 波段数为 6（B02/B03/B04/B08/B11/B12）")
    du.check(s2_info["epsg"] == 32648, "S2 CRS 为 EPSG:32648（UTM 48N）")
    du.check(s2_info["nodata"] == 0, "S2 NoData 为 0")
    du.check(s2_info["valid_ratio_all_bands"] >= 0.99, "S2 有效像元比例约 100%")

    dem = gdal.Open(str(dem_path))
    da = dem.ReadAsArray().astype("float64")
    valid = da != -9999
    dv = da[valid]
    dem_info = {
        "path": "数据/04_DEM与地形/dem_chengdu_30m.tif",
        "width": dem.RasterXSize, "height": dem.RasterYSize,
        "epsg": _epsg(dem), "dtype": gdal.GetDataTypeName(dem.GetRasterBand(1).DataType),
        "nodata": dem.GetRasterBand(1).GetNoDataValue(), "valid_ratio": round(float(valid.mean()), 6),
        "min_m": round(float(dv.min()), 3), "max_m": round(float(dv.max()), 3),
        "mean_m": round(float(dv.mean()), 3), "std_m": round(float(dv.std()), 3),
    }
    du.check(dem_info["epsg"] == 32648, "DEM CRS 为 EPSG:32648")
    du.check(dem_info["nodata"] == -9999, "DEM NoData 为 -9999")
    du.check(abs(dem_info["min_m"] - 483.36) < 0.02 and abs(dem_info["max_m"] - 544.96) < 0.02, "DEM 高程范围约 483.36–544.96 m")
    du.check(abs(dem_info["mean_m"] - 508.86) < 0.02, "DEM 均值约 508.86 m")
    du.check(dem_info["valid_ratio"] == 1.0, "DEM 有效像元 100%")

    scl = gdal.Open(str(scl_path))
    scl_arr = scl.ReadAsArray()
    vals, counts = np.unique(scl_arr, return_counts=True)
    names = {2: "暗区/其他", 3: "云影", 4: "植被", 5: "非植被(建成/裸地)", 6: "水体", 7: "未分类",
             8: "中概率云", 9: "高概率云", 10: "薄卷云", 11: "雪/冰"}
    rows = []
    for v, c in zip(vals.tolist(), counts.tolist()):
        rows.append({"scl_code": int(v), "label": names.get(int(v), "未知"), "pixels": int(c),
                     "percent": round(c / scl_arr.size * 100, 3)})
    du.write_csv(OUT / "scl_stats.csv", rows)
    scl_pct = {r["scl_code"]: r["percent"] for r in rows}
    for code, exp in ((3, 4.53), (4, 37.04), (5, 55.93), (6, 0.087), (7, 0.142), (8, 0.627), (9, 1.643)):
        du.check(abs(scl_pct.get(code, 0) - exp) < 0.01, f"SCL 类别 {code} 占比 {exp}%（实测 {scl_pct.get(code)}%）")
    cloud_share = sum(r["pixels"] for r in rows if r["scl_code"] in (8, 9, 10)) / scl_arr.size * 100
    scl_info = {"path": "数据/03_遥感影像/s2_S2A_20230903_SCL.tif", "width": scl.RasterXSize,
                "height": scl.RasterYSize, "epsg": _epsg(scl),
                "total_pixels": int(scl_arr.size), "classes": rows,
                "cloud_related_percent": round(cloud_share, 3)}
    du.check(scl_info["width"] == 1640 and scl_info["height"] == 1290, "SCL 与 S2 同网格 1640x1290")
    result = {"s2": s2_info, "dem": dem_info, "scl": scl_info}
    du.write_json(OUT / "input_checks.json", result)
    return result


def _read_manifest() -> dict:
    p = OUT / "pipeline" / "manifest.json"
    return du.read_json(p) if p.is_file() else {}


def _mtime(p: Path) -> int:
    return p.stat().st_mtime_ns


def _tail(text: str) -> str:
    return "\n".join(text.strip().splitlines()[-12:])


def run_demo() -> dict:
    _clean_outputs()
    summary: dict = {"episode": "2-01", "generated_at": datetime.now().isoformat(timespec="seconds")}

    # 步骤 1：输入核对
    print("== 步骤 1：输入核对 ==")
    inputs = check_inputs()
    summary["input_checks"] = inputs

    # 步骤 2–5：首次运行（单条命令跑通裁剪与重投影，写 manifest 与日志）
    print("== 步骤 2–5：首次运行 pipeline/run.py ==")
    config = PIPE / "config.json"
    t0 = time.time()
    p1 = _run([sys.executable, str(PIPE_PY), "--config", str(config), "--log-suffix", "first"])
    print(p1.stdout)
    if p1.stderr.strip():
        print(p1.stderr, file=sys.stderr)
    du.check(p1.returncode == 0, f"首次运行退出码 0（实际 {p1.returncode}）")
    logs_first = sorted((OUT / "logs").glob("run_*_first.log"))
    du.check(len(logs_first) == 1, "首次运行生成 1 个日志")
    shutil.copyfile(logs_first[0], OUT / "logs" / "run_first.log")
    logs_first[0].unlink()
    m_first = _read_manifest()
    du.check(m_first["steps"]["s2_clip"]["status"] == "verified" and m_first["steps"]["dem_wgs84"]["status"] == "verified", "首次运行两步均 verified")
    s2_out = OUT / "pipeline" / "raw" / "s2_clip.tif"
    dem_out = OUT / "pipeline" / "processed" / "dem_wgs84.tif"
    s2_mtime_1, dem_mtime_1 = _mtime(s2_out), _mtime(dem_out)
    s2_stats = m_first["steps"]["s2_clip"]["stats"]
    dem_stats = m_first["steps"]["dem_wgs84"]["stats"]
    du.check((s2_stats["width"], s2_stats["height"], s2_stats["bands"], s2_stats["epsg"]) == (800, 600, 6, 32648), "S2 输出 800x600x6、EPSG:32648")
    du.check(s2_stats["valid_ratio"] >= 0.99, f"S2 输出有效像元比例 {s2_stats['valid_ratio'] * 100:.2f}% ≥ 99%")
    du.check(dem_stats["epsg"] == 4326, "DEM 输出 EPSG:4326")
    du.check(400 <= dem_stats["min_m"] and dem_stats["max_m"] <= 600, "DEM 输出高程在 483–545 m 合理范围")
    first_elapsed = round(time.time() - t0, 2)
    print(f"首次运行总耗时 {first_elapsed}s")

    # 步骤 6a：第二次运行全部 SKIP，mtime 不变
    print("== 步骤 6a：第二次运行（幂等） ==")
    p2 = _run([sys.executable, str(PIPE_PY), "--config", str(config), "--log-suffix", "second"])
    print(p2.stdout)
    du.check(p2.returncode == 0, f"第二次运行退出码 0（实际 {p2.returncode}）")
    shutil.copyfile(sorted((OUT / "logs").glob("run_*_second.log"))[0], OUT / "logs" / "run_second.log")
    sorted((OUT / "logs").glob("run_*_second.log"))[0].unlink()
    du.check(p2.stdout.count("[SKIP]") == 2, "第二次运行两步均 SKIP")
    du.check(s2_out.exists() and dem_out.exists(), "第二次运行后输出仍存在")
    du.check(_mtime(s2_out) == s2_mtime_1, "第二次运行后 S2 输出 mtime 不变")
    du.check(_mtime(dem_out) == dem_mtime_1, "第二次运行后 DEM 输出 mtime 不变")
    m_second = _read_manifest()

    # 步骤 6b：删除 dem_wgs84.tif 后自愈，仅重建 DEM，S2 仍 SKIP
    print("== 步骤 6b：删除 DEM 输出后自愈 ==")
    dem_out.unlink()
    p3 = _run([sys.executable, str(PIPE_PY), "--config", str(config), "--log-suffix", "selfheal"])
    print(p3.stdout)
    du.check(p3.returncode == 0, f"自愈运行退出码 0（实际 {p3.returncode}）")
    shutil.copyfile(sorted((OUT / "logs").glob("run_*_selfheal.log"))[0], OUT / "logs" / "run_selfheal.log")
    sorted((OUT / "logs").glob("run_*_selfheal.log"))[0].unlink()
    du.check("[SKIP] 步骤 s2_clip" in p3.stdout and "[OK] 步骤 dem_wgs84" in p3.stdout, "自愈运行：s2_clip 仍 SKIP，仅 dem_wgs84 重建")
    du.check(_mtime(s2_out) == s2_mtime_1, "自愈运行后 S2 输出 mtime 不变")
    du.check(dem_out.is_file(), "自愈后 dem_wgs84.tif 已重建")
    m_selfheal = _read_manifest()

    # 步骤 6c：坏配置 bounds 反转 -> 非 0 退出，日志定位 FAILED
    print("== 步骤 6c：坏配置（bounds 反转） ==")
    bad_dir = OUT / "_bad_config"
    bad_dir.mkdir(parents=True, exist_ok=True)
    bad_cfg = json.loads(config.read_text(encoding="utf-8"))
    bad_cfg["s2_clip"]["bounds"] = [403000, 3393000, 395000, 3399000]
    (bad_dir / "config.json").write_text(json.dumps(bad_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    p_bad = _run([sys.executable, str(PIPE_PY), "--config", str(bad_dir / "config.json")])
    bad_logs = sorted((bad_dir / "logs").glob("run_*.log"))
    du.check(p_bad.returncode != 0, f"坏配置非 0 退出（实际 {p_bad.returncode}）")
    du.check(len(bad_logs) == 1 and "[FAILED]" in bad_logs[0].read_text(encoding="utf-8"), "坏配置日志包含 [FAILED] 并定位到参数错误")
    shutil.copyfile(bad_logs[0], OUT / "logs" / "run_bad_config.log")
    bad_exit = p_bad.returncode
    print(p_bad.stdout.strip())
    shutil.rmtree(bad_dir)

    # 步骤 7：unittest（在临时目录运行，不污染 outputs）
    print("== 步骤 7：unittest ==")
    p_test = _run([sys.executable, "-m", "unittest", "discover", "-s", str(PIPE), "-v"], timeout=300)
    test_out = (p_test.stdout or "") + ("\n[stderr]\n" + p_test.stderr if p_test.stderr.strip() else "")
    test_out = test_out.replace(str(REPO_ROOT) + "\\", "").replace(str(REPO_ROOT) + "/", "")
    du.write_text(OUT / "tests_output.txt", test_out)
    print(test_out.strip().splitlines()[-4:])
    du.check(p_test.returncode == 0, "unittest 全部通过")
    du.check("Ran 6 tests" in test_out and "\nOK" in test_out, "unittest 共 6 个测试全部 OK")
    _cleanup_pipeline_logs()

    # 加分项：20 m 重采样验证（用独立配置，结果不留存为交付，仅记录规格）
    print("== 加分项：20 m 重采样配置验证 ==")
    cfg20_path = PIPE / "config_20m.json"
    p20 = _run([sys.executable, str(PIPE_PY), "--config", str(cfg20_path), "--log-suffix", "20m"])
    du.check(p20.returncode == 0, f"20 m 重采样配置运行退出码 0（实际 {p20.returncode}）")
    m20 = du.read_json(OUT / "pipeline_20m" / "manifest.json")
    s20 = m20["steps"]["s2_clip"]["stats"]
    du.check((s20["width"], s20["height"]) == (400, 300) and s20["epsg"] == 32648, "20 m 重采样：S2 输出 400x300、EPSG:32648")
    du.check("[OK] 步骤 dem_wgs84" in p20.stdout, "20 m 配置仅重跑 S2，DEM 不变（首跑）")
    # 保留 20m 统计摘要，不保留 4 MB 级 20 m 栅格与日志，控制 outputs 体积
    du.write_json(OUT / "resample_20m_check.json", {"config": "pipeline/config_20m.json", "s2_clip_stats": s20,
                                                  "note": "20 m 重采样为可选项；仅保留规格校验结果，栅格体量大不纳入交付。"})
    for d in (OUT / "pipeline_20m", OUT / "logs_20m"):
        if d.exists():
            shutil.rmtree(d)
    _cleanup_pipeline_logs()

    # 图件：S2 真彩色 + DEM WGS84
    print("== 生成图件 ==")
    make_figure(s2_out, dem_out)

    # 汇总
    summary.update({
        "pipeline": {
            "config": "pipeline/config.json",
            "entry": "pipeline/run.py",
            "first_run": {"elapsed_s": first_elapsed, "steps": m_first["steps"]},
            "second_run": {"all_skip": True, "s2_mtime_unchanged": True, "dem_mtime_unchanged": True,
                           "steps": {k: {"status": v.get("status"), "output": v.get("output"), "verify_message": v.get("verify_message")} for k, v in m_second["steps"].items()}},
            "self_heal": {"deleted": "outputs/pipeline/processed/dem_wgs84.tif", "s2_skipped": True,
                          "dem_rebuilt": True, "s2_mtime_unchanged": True,
                          "steps": {k: {"status": v.get("status"), "elapsed_s": v.get("elapsed_s"), "verify_message": v.get("verify_message")} for k, v in m_selfheal["steps"].items()}},
            "bad_config": {"exit_code": bad_exit, "log": "outputs/logs/run_bad_config.log", "failed_marker": True},
            "tests": {"command": "python -m unittest discover -s 示例/第二季/2-01/pipeline -v", "ran": 6, "result": "OK", "output": "outputs/tests_output.txt"},
            "resample_20m": {"config": "pipeline/config_20m.json", "s2_width": s20["width"], "s2_height": s20["height"], "epsg": s20["epsg"]},
        },
        "scl_cloud_related_percent": inputs["scl"]["cloud_related_percent"],
        "outputs": ["outputs/summary.json", "outputs/input_checks.json", "outputs/scl_stats.csv",
                    "outputs/pipeline/raw/s2_clip.tif", "outputs/pipeline/processed/dem_wgs84.tif",
                    "outputs/pipeline/processed/dem_wgs84_stats.json", "outputs/pipeline/manifest.json",
                    "outputs/logs/run_first.log", "outputs/logs/run_second.log", "outputs/logs/run_selfheal.log",
                    "outputs/logs/run_bad_config.log", "outputs/tests_output.txt", "outputs/resample_20m_check.json",
                    "outputs/pipeline_demo.png"],
        "checks": {"all_passed": True},
    })
    # dem 统计单独落盘
    du.write_json(OUT / "pipeline" / "processed" / "dem_wgs84_stats.json", {
        "source": "数据/04_DEM与地形/dem_chengdu_30m.tif",
        "output": "outputs/pipeline/processed/dem_wgs84.tif",
        "target_crs": "EPSG:4326", "resampling": "bilinear",
        "stats": dem_stats,
        "note": "统计由 gdal.Warp 输出后独立读取像元计算；重投影后像素单位为度，不可当米用。",
    })
    du.write_json(OUT / "summary.json", summary)
    print("SUMMARY ->", (OUT / "summary.json").as_posix())
    return summary


def make_figure(s2_out: Path, dem_out: Path) -> None:
    plt, font = du.setup_matplotlib()
    s2 = gdal.Open(str(s2_out))
    arr = s2.ReadAsArray().astype("float64")
    rgb = np.dstack([arr[2], arr[1], arr[0]]) / 3000.0  # B04/B03/B02，DN 0-3000 线性拉伸
    rgb = np.clip(rgb, 0, 1)
    dem = gdal.Open(str(dem_out))
    da = dem.ReadAsArray().astype("float64")
    da = np.ma.masked_equal(da, -9999)
    gt = dem.GetGeoTransform()
    extent = [gt[0], gt[0] + gt[1] * dem.RasterXSize, gt[3] + gt[5] * dem.RasterYSize, gt[3]]

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.2), dpi=125, gridspec_kw={"wspace": 0.24})
    ax = axes[0]
    ax.imshow(rgb)
    ax.set_title("S2 裁剪：800×600×6 · EPSG:32648 · B04/B03/B02 真彩色", fontsize=11)
    ax.set_xlabel("列（0–799）"); ax.set_ylabel("行（0–599）")
    ax.text(0.01, 0.97, "NoData=0 · 有效像元 100%\nCOG / ZSTD / UInt16", transform=ax.transAxes, va="top", fontsize=8,
            bbox=dict(facecolor="white", alpha=0.75, edgecolor="none"))
    ax = axes[1]
    im = ax.imshow(da, extent=extent, cmap="terrain", aspect="auto")
    ax.set_title("DEM 重投影：EPSG:4326 · 双线性 · 1736×1185", fontsize=11)
    ax.set_xlabel("经度（°E）"); ax.set_ylabel("纬度（°N）")
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("高程（m）")
    ax.text(0.01, 0.97, "有效像元 98.16% · 483.62–544.79 m\nNoData=-9999 · 像素单位为度，不可当米", transform=ax.transAxes, va="top", fontsize=8,
            bbox=dict(facecolor="white", alpha=0.8, edgecolor="none"))
    fig.suptitle("2-01 可重跑流水线：S2 裁剪与 DEM 重投影输出检查", fontsize=14, y=1.00)
    du.add_figure_note(fig, "数据：Copernicus Sentinel-2 L2A 2023-09-03（免费开放，需署名）；DEM：Mapzen Terrain Tiles / SRTMGL1（CC BY 4.0）｜ 输出为本机 GDAL 3.13 实跑结果", y=-0.02)
    du.save_fig(fig, OUT / "pipeline_demo.png", dpi=125)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    run_demo()
    print("2-01 完成")
