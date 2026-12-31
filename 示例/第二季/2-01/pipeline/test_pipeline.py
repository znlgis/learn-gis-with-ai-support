# -*- coding: utf-8 -*-
"""2-01 流水线 unittest 测试：规格、幂等、自愈、错误配置、20 m 重采样。

运行（仓库根或本集目录）：
    python -m unittest discover -s 示例/第二季/2-01/pipeline -v
测试全部在临时目录中执行，不改动 outputs/ 下的正式产物。
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()

PIPELINE_DIR = Path(__file__).resolve().parent
EPISODE_DIR = PIPELINE_DIR.parent
BASE_CONFIG = json.loads((PIPELINE_DIR / "config.json").read_text(encoding="utf-8"))
PIPELINE_PY = PIPELINE_DIR / "run.py"


def _find_root() -> Path:
    for cand in (EPISODE_DIR, *EPISODE_DIR.parents):
        if (cand / "数据").is_dir() and (cand / "视频文案").is_dir():
            return cand
    raise FileNotFoundError("repo root not found")


REPO_ROOT = _find_root()


def _run(config_path: Path, cwd: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(PIPELINE_PY), "--config", str(config_path)],
        cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )


def _epsg(ds) -> int:
    srs = osr.SpatialReference()
    srs.ImportFromWkt(ds.GetProjection())
    return int(srs.GetAuthorityCode(None))


class PipelineTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="pipeline_2_01_test_")
        self.tmp = Path(self._tmp.name)
        self.cfg = copy.deepcopy(BASE_CONFIG)
        self.cfg["outputs"] = {
            "raw": str(self.tmp / "raw"),
            "processed": str(self.tmp / "processed"),
            "logs": str(self.tmp / "logs"),
            "manifest": str(self.tmp / "manifest.json"),
        }
        self.config_path = self.tmp / "config.json"
        self._write_cfg()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_cfg(self) -> None:
        self.config_path.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    def _manifest(self) -> dict:
        return json.loads((self.tmp / "manifest.json").read_text(encoding="utf-8"))

    def test_01_outputs_exist_and_specs(self) -> None:
        proc = _run(self.config_path, self.tmp)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        s2_path, dem_path = self.tmp / "raw" / "s2_clip.tif", self.tmp / "processed" / "dem_wgs84.tif"
        self.assertTrue(s2_path.is_file())
        self.assertTrue(dem_path.is_file())
        ds = gdal.Open(str(s2_path))
        self.assertEqual((ds.RasterXSize, ds.RasterYSize, ds.RasterCount), (800, 600, 6))
        self.assertEqual(_epsg(ds), 32648)
        self.assertEqual(ds.GetRasterBand(1).GetNoDataValue(), 0)
        arr = ds.ReadAsArray()
        self.assertGreaterEqual(float((arr != 0).all(axis=0).mean()), 0.99)
        self.assertEqual(gdal.GetDataTypeName(ds.GetRasterBand(1).DataType), "UInt16")
        ds = None
        ddem = gdal.Open(str(dem_path))
        self.assertEqual(_epsg(ddem), 4326)
        self.assertEqual(ddem.GetRasterBand(1).GetNoDataValue(), -9999)
        a = ddem.ReadAsArray()
        vals = a[a != -9999].astype("float64")
        self.assertGreater(vals.size, 0)
        self.assertGreaterEqual(float(vals.min()), 400.0)
        self.assertLessEqual(float(vals.max()), 600.0)
        self.assertGreater(float((a != -9999).mean()), 0.95)
        self.assertEqual(gdal.GetDriverByName("GTiff") is not None, True)
        manifest = self._manifest()
        for step in ("s2_clip", "dem_wgs84"):
            self.assertEqual(manifest["steps"][step]["status"], "verified")
            self.assertIn("verify_message", manifest["steps"][step])

    def test_02_second_run_skips_without_touching_outputs(self) -> None:
        p1 = _run(self.config_path, self.tmp)
        self.assertEqual(p1.returncode, 0, p1.stdout + p1.stderr)
        s2_path, dem_path = self.tmp / "raw" / "s2_clip.tif", self.tmp / "processed" / "dem_wgs84.tif"
        m1 = (s2_path.stat().st_mtime_ns, dem_path.stat().st_mtime_ns)
        p2 = _run(self.config_path, self.tmp)
        self.assertEqual(p2.returncode, 0, p2.stdout + p2.stderr)
        self.assertIn("[SKIP] 步骤 s2_clip", p2.stdout)
        self.assertIn("[SKIP] 步骤 dem_wgs84", p2.stdout)
        self.assertNotIn("[OK] 步骤", p2.stdout)
        m2 = (s2_path.stat().st_mtime_ns, dem_path.stat().st_mtime_ns)
        self.assertEqual(m1, m2, "第二次运行不应改写输出文件")

    def test_03_deleted_output_is_rebuilt_and_other_skipped(self) -> None:
        self.assertEqual(_run(self.config_path, self.tmp).returncode, 0)
        s2_path, dem_path = self.tmp / "raw" / "s2_clip.tif", self.tmp / "processed" / "dem_wgs84.tif"
        s2_mtime = s2_path.stat().st_mtime_ns
        dem_path.unlink()
        p3 = _run(self.config_path, self.tmp)
        self.assertEqual(p3.returncode, 0, p3.stdout + p3.stderr)
        self.assertIn("[SKIP] 步骤 s2_clip", p3.stdout)
        self.assertIn("[OK] 步骤 dem_wgs84", p3.stdout)
        self.assertTrue(dem_path.is_file())
        self.assertEqual(s2_path.stat().st_mtime_ns, s2_mtime)
        manifest = self._manifest()
        self.assertEqual(manifest["steps"]["s2_clip"]["status"], "verified")
        self.assertEqual(manifest["steps"]["dem_wgs84"]["status"], "verified")

    def test_04_bad_config_bounds_exits_nonzero_and_logs_failure(self) -> None:
        self.assertEqual(_run(self.config_path, self.tmp).returncode, 0)
        s2_path = self.tmp / "raw" / "s2_clip.tif"
        before = s2_path.stat().st_mtime_ns
        self.cfg["s2_clip"]["bounds"] = [403000, 3393000, 395000, 3399000]
        self._write_cfg()
        p = _run(self.config_path, self.tmp)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("bounds", p.stdout + p.stderr)
        logs = sorted((self.tmp / "logs").glob("*.log"))
        self.assertTrue(logs)
        self.assertIn("[FAILED]", logs[-1].read_text(encoding="utf-8"))
        self.assertEqual(s2_path.stat().st_mtime_ns, before)

    def test_05_missing_input_exits_nonzero(self) -> None:
        self.cfg["inputs"]["s2"] = "数据/03_遥感影像/不存在的文件.tif"
        self._write_cfg()
        p = _run(self.config_path, self.tmp)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.returncode, 2)
        logs = sorted((self.tmp / "logs").glob("*.log"))
        self.assertTrue(logs)
        self.assertIn("输入文件不存在", logs[-1].read_text(encoding="utf-8"))

    def test_06_20m_resample_option(self) -> None:
        self.cfg["s2_clip"]["pixel_size_m"] = 20
        self.cfg["s2_clip"]["width"] = None
        self.cfg["s2_clip"]["height"] = None
        self._write_cfg()
        p = _run(self.config_path, self.tmp)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ds = gdal.Open(str(self.tmp / "raw" / "s2_clip.tif"))
        self.assertEqual((ds.RasterXSize, ds.RasterYSize), (400, 300))
        gt = ds.GetGeoTransform()
        self.assertAlmostEqual(gt[1], 20.0, places=6)
        self.assertAlmostEqual(abs(gt[5]), 20.0, places=6)
        self.assertEqual(_epsg(ds), 32648)


if __name__ == "__main__":
    unittest.main(verbosity=2)
