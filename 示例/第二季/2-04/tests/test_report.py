# -*- coding: utf-8 -*-
"""2-04 输出与报告校验（pytest）。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

EP = Path(__file__).resolve().parents[1]
OUT = EP / "outputs"


def _load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def test_ols_numbers():
    o = _load("ols_results.json")
    assert [t["coef"] for t in o["terms"]] == [68.619, -1.597, -0.274]
    assert o["r2"] == 0.552 and o["corr_INC_HOVAL"] == 0.5
    assert [t["t"] for t in o["terms"]] == [14.49, -4.78, -2.65]
    assert o["terms"][1]["p"] < 0.001 and abs(o["terms"][2]["p"] - 0.011) < 0.001


def test_cv_numbers():
    c = _load("cv_results.json")
    assert round(c["random_5fold_seed42"]["rmse"], 2) == 12.79 and abs(c["random_5fold_seed42"]["r2"] - 0.403) < 0.001
    assert round(c["spatial_block_KBinsDiscretizer"]["rmse"], 2) == 12.6
    assert abs(c["spatial_block_KBinsDiscretizer"]["r2_global"] - 0.421) < 0.001
    assert abs(c["spatial_block_KBinsDiscretizer"]["r2_block"] - 0.117) < 0.001
    assert c["spatial_block_KBinsDiscretizer"]["block_sizes_sorted"] == [4, 4, 5, 5, 6, 6, 6, 6, 7]
    assert abs(c["spatial_block_qcut_comparison"]["rmse"] - 12.67) < 0.01
    assert abs(c["spatial_block_qcut_comparison"]["r2_global"] - 0.414) < 0.001
    sc = c["seed_scan_200"]
    assert abs(sc["r2_min"] - 0.21) < 0.01 and abs(sc["r2_max"] - 0.53) < 0.01


def test_lisa_and_ndvi():
    la = _load("lisa_results.json")
    assert la["cluster_counts"] == {"HH": 10, "LL": 3, "LH": 1, "HL": 0, "ns": 35}
    assert la["hh_polyids"] == [11, 15, 16, 18, 24, 25, 26, 28, 29, 37]
    assert abs(la["hh_mean_INC"] - 10.25) < 0.01 and abs(la["rest_mean_INC"] - 15.43) < 0.01
    assert la["welch_INC_p"] < 0.01
    g = _load("global_moran_crime.json")
    assert g["i"] == 0.5002 and g["p_two_sided"] == 0.001
    nd = _load("ndvi_stats.json")
    assert [r["mean"] for r in nd["rows"]] == [0.3874, 0.3303, 0.3678, 0.3419, 0.4058]
    assert [r["valid_pct"] for r in nd["rows"]] == [100.0, 98.88, 96.94, 100.0, 92.69]


def test_report_and_selfcheck():
    for name in ("report.md", "diagnostics.png", "spatial_blocks_lisa.png", "cv_comparison.png", "ndvi_uncertainty.png"):
        p = OUT / name
        assert p.is_file() and p.stat().st_size > 0, name
    rc = subprocess.run([sys.executable, str(EP / "report_check.py")], capture_output=True, text=True, encoding="utf-8")
    assert rc.returncode == 0, rc.stdout + rc.stderr
    assert "PASS" in rc.stdout
