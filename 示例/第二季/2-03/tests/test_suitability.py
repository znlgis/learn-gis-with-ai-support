# -*- coding: utf-8 -*-
"""2-03 适宜性输出校验（pytest）。"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from osgeo import gdal, osr

gdal.UseExceptions()

EP = Path(__file__).resolve().parents[1]
OUT = EP / "outputs"


def _load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def _epsg(ds) -> int:
    srs = osr.SpatialReference()
    srs.ImportFromWkt(ds.GetProjection())
    return int(srs.GetAuthorityCode(None))


def test_template_and_input_stats():
    s = _load("summary.json")
    t = s["template"]
    assert (t["width"], t["height"], t["epsg"], t["pixel_size_m"]) == (1640, 1290, 32648, 10)
    wc = s["worldcover_pct"]
    assert wc["树木"] == 25.56 and wc["建成区"] == 54.91 and wc["永久水体"] == 0.43
    sl = s["slope"]
    assert abs(sl["mean_deg"] - 2.412) < 0.005
    assert sl["percentiles"]["P50"] == 2.124 and sl["percentiles"]["P90"] == 4.3
    assert sl["le_2deg_pct"] == 46.19 and sl["gt_5deg_pct"] == 5.94


def test_weights_sum_and_scores():
    w = _load("weights_and_scores.json")
    for k, v in w["weights"].items():
        assert abs(v["slope"] + v["worldcover"] + v["road_dist"] + v["water_dist"] - 1.0) < 1e-9, k
    for k, st in w["layer_score_stats"].items():
        assert 0 <= st["min"] and st["max"] <= 100, k
    assert w["water_pixels_mean_score"] < w["nonwater_pixels_mean_score"] - 5


def test_regional_rasters_same_grid():
    for fn, dt, epsg in (("suitability_base.tif", "Float32", 32648), ("suitability_base_classes.tif", "Byte", 32648),
                         ("suitability_terrain_first.tif", "Float32", 32648), ("suitability_access_first.tif", "Float32", 32648)):
        ds = gdal.Open(str(OUT / fn))
        assert ds is not None, fn
        assert (ds.RasterXSize, ds.RasterYSize) == (1640, 1290), fn
        assert _epsg(ds) == epsg, fn
        assert gdal.GetDataTypeName(ds.GetRasterBand(1).DataType) == dt, fn
        gt = ds.GetGeoTransform()
        assert abs(gt[1] - 10.0) < 1e-6 and abs(gt[5] + 10.0) < 1e-6, fn
        assert abs(gt[0] - 392642.0278395305) < 1e-3 and abs(gt[3] - 3399661.1896178434) < 1e-3, fn
    cls = gdal.Open(str(OUT / "suitability_base_classes.tif")).ReadAsArray()
    assert sorted(np.unique(cls).tolist()) == [1, 2, 3, 4, 5]
    base = gdal.Open(str(OUT / "suitability_base.tif")).ReadAsArray()
    assert np.isfinite(base).all()


def test_sensitivity_numbers_and_outputs():
    s = _load("summary.json")
    se = s["sensitivity"]
    assert se["p90_thresholds"] == {"base": 74.75, "terrain_first": 81.75, "access_first": 77.5}
    assert se["jaccard_top10"]["base__terrain_first"] == 0.6566
    assert se["jaccard_top10"]["base__access_first"] == 0.632
    assert se["spearman_full"]["base__terrain_first"] == 0.8667
    assert s["water_check"]["water_pixels_in_top10pct"] == 0
    assert s["base_classes"]["areas_km2"]["5"] == 60.53
    for name in ("suitability_base.png", "sensitivity_comparison.png", "sensitivity_jaccard.png",
                 "sensitivity_metrics.csv", "sensitivity_class_composition.csv", "suitability_area_by_class.csv",
                 "worldcover_stats.csv", "slope_distribution.csv", "weights_and_scores.json", "distance_layers.json"):
        p = OUT / name
        assert p.is_file() and p.stat().st_size > 0, name
