# -*- coding: utf-8 -*-
"""2-01 可重跑遥感预处理流水线（GDAL + Python，幂等 + 自愈 + 日志 + 自检）。

用法（仓库根或任意目录）：
    python 示例/第二季/2-01/pipeline/run.py --config 示例/第二季/2-01/pipeline/config.json

步骤：s2_clip（S2 堆栈裁剪到 800x600 或按 pixel_size_m 重采样）与 dem_wgs84（DEM 重投影到 EPSG:4326）。
退出码：0 全部 OK/SKIP；1 某步骤失败；2 配置/参数错误。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()


def find_repo_root(start: Path) -> Path:
    p = Path(start).resolve()
    if p.is_file():
        p = p.parent
    for cand in (p, *p.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise FileNotFoundError("找不到同时含 数据/ 与 视频文案/ 的仓库根")


EPISODE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = find_repo_root(EPISODE_DIR)


class ConfigError(ValueError):
    """配置或参数错误（退出码 2）。"""


class StepError(RuntimeError):
    """步骤执行失败（退出码 1）。"""


class Logger:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = path.open("w", encoding="utf-8")
        self._lines: list[str] = []

    def log(self, level: str, msg: str) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{ts} [{level}] {msg}"
        self._fh.write(line + "\n")
        self._fh.flush()
        self._lines.append(line)
        print(line)

    def close(self) -> None:
        self._fh.close()


def _abs(path_str: str) -> Path:
    p = Path(path_str)
    return p if p.is_absolute() else (REPO_ROOT / p)


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def load_config(config_path: Path) -> dict:
    if not config_path.is_file():
        raise ConfigError(f"配置文件不存在: {config_path}")
    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"配置不是合法 JSON: {exc}") from exc
    for key in ("inputs", "outputs", "s2_clip", "dem_wgs84"):
        if key not in cfg or not isinstance(cfg[key], dict):
            raise ConfigError(f"配置缺少对象字段: {key}")
    for key in ("s2", "scl", "dem"):
        if key not in cfg["inputs"]:
            raise ConfigError(f"配置缺少 inputs.{key}")
        if not _abs(cfg["inputs"][key]).is_file():
            raise ConfigError(f"输入文件不存在: {cfg['inputs'][key]}")
    for key in ("raw", "processed", "logs", "manifest"):
        if key not in cfg["outputs"]:
            raise ConfigError(f"配置缺少 outputs.{key}")
    sc = cfg["s2_clip"]
    bounds = sc.get("bounds")
    if not (isinstance(bounds, list) and len(bounds) == 4 and all(isinstance(v, (int, float)) for v in bounds)):
        raise ConfigError("s2_clip.bounds 必须是 4 个数的数组 [xmin, ymin, xmax, ymax]")
    xmin, ymin, xmax, ymax = bounds
    if not (xmin < xmax and ymin < ymax):
        raise ConfigError(f"s2_clip.bounds 参数错误：要求 xmin<xmax 且 ymin<ymax，实际为 {bounds}")
    ps = sc.get("pixel_size_m")
    if ps is not None:
        if not (isinstance(ps, (int, float)) and ps > 0):
            raise ConfigError("s2_clip.pixel_size_m 必须为正数或 null")
        if sc.get("width") or sc.get("height"):
            raise ConfigError("s2_clip 不能同时指定 width/height 与 pixel_size_m（等价于 -ts 与 -tr 互斥）")
    else:
        if not (isinstance(sc.get("width"), int) and isinstance(sc.get("height"), int) and sc["width"] > 0 and sc["height"] > 0):
            raise ConfigError("s2_clip 需要正整数 width/height，或指定 pixel_size_m")
    if sc.get("resampling") not in ("near", "bilinear", "cubic", "average"):
        raise ConfigError("s2_clip.resampling 非法")
    if cfg["dem_wgs84"].get("target_crs") != "EPSG:4326":
        raise ConfigError("dem_wgs84.target_crs 必须为 EPSG:4326")
    if cfg["dem_wgs84"].get("resampling") not in ("bilinear", "near", "cubic", "average"):
        raise ConfigError("dem_wgs84.resampling 非法")
    vrm = cfg.get("valid_ratio_min", 0.99)
    if not (isinstance(vrm, (int, float)) and 0 < vrm <= 1):
        raise ConfigError("valid_ratio_min 必须在 (0, 1] 内")
    return cfg


def _epsg(ds: gdal.Dataset) -> int | None:
    srs = osr.SpatialReference()
    srs.ImportFromWkt(ds.GetProjection())
    code = srs.GetAuthorityCode(None)
    try:
        return int(code) if code else None
    except ValueError:
        return None


def _valid_ratio(raster: np.ndarray, nodata, all_bands: bool = False) -> float:
    if nodata is None:
        if all_bands and raster.ndim == 3:
            return float((raster != 0).all(axis=0).mean())
        return 1.0
    if raster.ndim == 3:
        valid = raster != nodata
        return float(valid.all(axis=0).mean()) if all_bands else float(valid.all(axis=0).mean())
    return float((raster != nodata).mean())


def verify_output(step: str, path: Path, cfg: dict) -> tuple[bool, str, dict]:
    """独立校验输出文件规格；返回 (ok, message, stats)。"""
    if not path.is_file():
        return False, f"输出不存在: {_rel(path)}", {}
    if path.stat().st_size == 0:
        return False, f"输出为空文件: {_rel(path)}", {}
    try:
        ds = gdal.Open(str(path))
    except Exception as exc:  # noqa: BLE001
        return False, f"GDAL 无法打开输出: {exc}", {}
    if ds is None:
        return False, "GDAL 无法打开输出", {}
    bands, width, height = ds.RasterCount, ds.RasterXSize, ds.RasterYSize
    epsg = _epsg(ds)
    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()
    arr = ds.ReadAsArray()
    dtype = gdal.GetDataTypeName(band.DataType)
    stats: dict = {"width": width, "height": height, "bands": bands, "epsg": epsg,
                   "nodata": nodata, "dtype": dtype, "size_bytes": path.stat().st_size}
    if step == "s2_clip":
        sc = cfg["s2_clip"]
        exp_w, exp_h = width, height
        if sc.get("pixel_size_m") is None:
            exp_w, exp_h = sc["width"], sc["height"]
        else:
            xmin, ymin, xmax, ymax = sc["bounds"]
            exp_w = int(round((xmax - xmin) / sc["pixel_size_m"]))
            exp_h = int(round((ymax - ymin) / sc["pixel_size_m"]))
        valid = _valid_ratio(arr, nodata if nodata is not None else 0, all_bands=True) if nodata is not None else float((arr != 0).all(axis=0).mean())
        stats["valid_ratio"] = round(valid, 6)
        stats["expected_width"] = exp_w
        stats["expected_height"] = exp_h
        ok = True
        problems = []
        if (width, height) != (exp_w, exp_h):
            problems.append(f"尺寸 {width}x{height} != 期望 {exp_w}x{exp_h}")
        if bands != 6:
            problems.append(f"波段数 {bands} != 6")
        if dtype != sc.get("output_type", "UInt16"):
            problems.append(f"数据类型 {dtype} != {sc.get('output_type')}")
        if epsg != 32648:
            problems.append(f"CRS EPSG:{epsg} != EPSG:32648")
        if nodata not in (0, 0.0):
            problems.append(f"NoData {nodata} != 0")
        if valid < float(cfg.get("valid_ratio_min", 0.99)):
            problems.append(f"有效像元比例 {valid:.4f} < {cfg.get('valid_ratio_min', 0.99)}")
        if problems:
            return False, "; ".join(problems), stats
        return True, f"{width}x{height}, EPSG:{epsg}, bands={bands}, valid={valid * 100:.2f}%", stats
    if step == "dem_wgs84":
        valid_mask = arr != nodata
        vals = arr[valid_mask].astype("float64")
        stats["valid_ratio"] = round(float(valid_mask.mean()), 6)
        stats["min_m"] = round(float(vals.min()), 3) if vals.size else None
        stats["max_m"] = round(float(vals.max()), 3) if vals.size else None
        stats["mean_m"] = round(float(vals.mean()), 3) if vals.size else None
        problems = []
        if bands != 1:
            problems.append(f"波段数 {bands} != 1")
        if epsg != 4326:
            problems.append(f"CRS EPSG:{epsg} != EPSG:4326")
        if nodata not in (-9999, -9999.0):
            problems.append(f"NoData {nodata} != -9999")
        if float(cfg.get("valid_ratio_min", 0.99)) > 0.99 and stats["valid_ratio"] is not None and stats["valid_ratio"] < 0.95:
            problems.append(f"有效像元比例过低: {stats['valid_ratio']}")
        if vals.size == 0:
            problems.append("全部为 NoData")
        elif not (400 <= float(vals.min()) and float(vals.max()) <= 600):
            problems.append(f"高程范围异常: {vals.min():.2f}–{vals.max():.2f} m")
        if problems:
            return False, "; ".join(problems), stats
        return True, f"{width}x{height}, EPSG:{epsg}, valid={stats['valid_ratio'] * 100:.2f}%, min={stats['min_m']} m, max={stats['max_m']} m, mean={stats['mean_m']} m", stats
    return False, f"未知步骤: {step}", stats


def step_s2_clip(cfg: dict, out_path: Path, logger: Logger) -> None:
    sc = cfg["s2_clip"]
    src = _abs(cfg["inputs"]["s2"])
    kwargs = dict(
        format="COG",
        creationOptions=["COMPRESS=ZSTD", "PREDICTOR=2", "OVERVIEWS=NONE", "BIGTIFF=IF_SAFER"],
        outputBounds=[float(v) for v in sc["bounds"]],
        srcNodata=sc.get("nodata", 0),
        dstNodata=sc.get("nodata", 0),
        outputType=gdal.GDT_UInt16,
        resampleAlg=sc.get("resampling", "near"),
    )
    if sc.get("pixel_size_m") is not None:
        ps = float(sc["pixel_size_m"])
        kwargs["xRes"] = ps
        kwargs["yRes"] = ps
    else:
        kwargs["width"] = int(sc["width"])
        kwargs["height"] = int(sc["height"])
    logger.log("INFO", f"s2_clip 参数摘要: bounds={sc['bounds']}, " + (f"pixel_size_m={sc.get('pixel_size_m')}" if sc.get("pixel_size_m") is not None else f"size={sc['width']}x{sc['height']}") + f", resampling={sc.get('resampling')}, nodata={sc.get('nodata', 0)}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.Warp(str(out_path), str(src), **kwargs)
    if ds is None:
        raise StepError("gdal.Warp 返回 None")
    ds.FlushCache()
    ds = None


def step_dem_wgs84(cfg: dict, out_path: Path, logger: Logger) -> None:
    dc = cfg["dem_wgs84"]
    src = _abs(cfg["inputs"]["dem"])
    logger.log("INFO", f"dem_wgs84 参数摘要: target_crs={dc['target_crs']}, resampling={dc['resampling']}, nodata={dc.get('nodata', -9999)}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.Warp(
        str(out_path), str(src), format="COG",
        creationOptions=["COMPRESS=ZSTD", "PREDICTOR=3", "OVERVIEWS=NONE", "BIGTIFF=IF_SAFER"],
        dstSRS=dc["target_crs"], resampleAlg=dc["resampling"],
        srcNodata=dc.get("nodata", -9999), dstNodata=dc.get("nodata", -9999),
        outputType=gdal.GDT_Float32,
    )
    if ds is None:
        raise StepError("gdal.Warp 返回 None")
    ds.FlushCache()
    ds = None


STEPS = {
    "s2_clip": (step_s2_clip, lambda cfg, out: out / "s2_clip.tif"),
    "dem_wgs84": (step_dem_wgs84, lambda cfg, out: out / "dem_wgs84.tif"),
}


def _write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _prune_empty_and_stale(out_dirs: list[Path]) -> None:
    """不自动删除已完成输出；仅在 force=true 时由调用方清理。"""
    return None


def run(config_path: Path, log_suffix: str | None = None, verbose: bool = True) -> int:
    t_start = time.time()
    cfg: dict | None = None
    log_dir = config_path.parent / "logs"
    log_name = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}" + (f"_{log_suffix}" if log_suffix else "") + ".log"
    # 配置校验失败时日志写到 config 同级的 logs/ 下，保证失败可定位且不污染其他目录
    try:
        cfg = load_config(config_path)
        log_dir = _abs(cfg["outputs"]["logs"])
    except ConfigError as exc:
        logger = Logger(log_dir / log_name)
        logger.log("FAILED", f"配置校验失败: {exc}")
        logger.log("INFO", f"配置文件: {_rel(config_path)}")
        logger.close()
        print(f"[FAILED] 配置错误: {exc}", file=sys.stderr)
        return 2
    logger = Logger(log_dir / log_name)
    logger.log("INFO", f"配置: {_rel(config_path)}")
    logger.log("INFO", f"仓库根: {_rel(REPO_ROOT) or '.'}")
    try:
        out_raw = _abs(cfg["outputs"]["raw"])
        out_proc = _abs(cfg["outputs"]["processed"])
        manifest_path = _abs(cfg["outputs"]["manifest"])
        manifest = {"config": _rel(config_path), "repo_root_relative": True, "steps": {}, "updated_at": None}
        if manifest_path.is_file():
            try:
                old = json.loads(manifest_path.read_text(encoding="utf-8"))
                if isinstance(old.get("steps"), dict):
                    manifest["steps"] = old["steps"]
            except Exception:  # noqa: BLE001
                logger.log("WARN", "旧 manifest 无法解析，按首次运行处理")
        if cfg.get("force"):
            logger.log("INFO", "force=true：忽略 manifest 缓存，全部重跑")
            manifest["steps"] = {}
        out_dirs = {"s2_clip": out_raw, "dem_wgs84": out_proc}
        failures = 0
        for step, (fn, path_fn) in STEPS.items():
            t0 = time.time()
            out_path = path_fn(cfg, out_dirs[step])
            prev = manifest["steps"].get(step, {})
            logger.log("START", f"步骤 {step} -> {_rel(out_path)}")
            # 幂等判断：manifest 标记 verified 且重新 verify 当前文件通过，才 SKIP
            if not cfg.get("force") and prev.get("status") == "verified" and out_path.is_file():
                ok, msg, stats = verify_output(step, out_path, cfg)
                if ok:
                    elapsed = time.time() - t0
                    logger.log("SKIP", f"步骤 {step} 未重跑（manifest=verified 且输出校验通过）: {msg}; 耗时 {elapsed:.2f}s")
                    prev["last_verified_at"] = _now()
                    prev["verify_message"] = msg
                    prev["stats"] = stats
                    manifest["steps"][step] = prev
                    manifest["updated_at"] = _now()
                    _write_manifest(manifest_path, manifest)
                    continue
                logger.log("WARN", f"步骤 {step} manifest=verified 但输出校验失败（{msg}），将重建")
            try:
                if out_path.exists():
                    out_path.unlink()
                fn(cfg, out_path, logger)
                ok, msg, stats = verify_output(step, out_path, cfg)
                elapsed = time.time() - t0
                if not ok:
                    raise StepError(f"verify 失败: {msg}")
                manifest["steps"][step] = {
                    "status": "verified", "output": _rel(out_path), "elapsed_s": round(elapsed, 3),
                    "verified_at": _now(), "verify_message": msg, "stats": stats,
                }
                manifest["updated_at"] = _now()
                _write_manifest(manifest_path, manifest)
                logger.log("OK", f"步骤 {step} -> {_rel(out_path)} ({msg}); 耗时 {elapsed:.2f}s; 退出码 0")
            except Exception as exc:  # noqa: BLE001
                elapsed = time.time() - t0
                manifest["steps"][step] = {"status": "failed", "output": _rel(out_path), "elapsed_s": round(elapsed, 3),
                                           "failed_at": _now(), "error": str(exc)}
                manifest["updated_at"] = _now()
                _write_manifest(manifest_path, manifest)
                logger.log("FAILED", f"步骤 {step} 失败: {exc}; 耗时 {elapsed:.2f}s")
                logger.log("ERROR", traceback.format_exc().strip().splitlines()[-1])
                failures += 1
        logger.log("INFO", f"流水线结束: failures={failures}, 总耗时 {time.time() - t_start:.2f}s")
        logger.close()
        return 0 if failures == 0 else 1
    except Exception as exc:  # noqa: BLE001
        logger.log("FAILED", f"流水线异常终止: {exc}")
        logger.close()
        print(f"[FAILED] {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description="2-01 可重跑流水线")
    ap.add_argument("--config", default=str(EPISODE_DIR / "pipeline" / "config.json"),
                    help="配置文件路径（相对路径先按当前目录解析，再按仓库根解析）")
    ap.add_argument("--log-suffix", default=None, help="日志文件名后缀")
    args = ap.parse_args(argv)
    cp = Path(args.config)
    if not cp.is_absolute():
        if cp.exists():
            cp = cp.resolve()
        else:
            cp = _abs(args.config)
    return run(cp.resolve(), log_suffix=args.log_suffix)


if __name__ == "__main__":
    sys.exit(main())
