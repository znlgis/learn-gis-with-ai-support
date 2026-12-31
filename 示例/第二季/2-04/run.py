# -*- coding: utf-8 -*-
"""2-04 一键复现：Columbus 横断面 OLS + 随机 5 折 / 空间块 CV + LISA + NDVI 时序不确定性。

运行（任意 cwd）：python 示例/第二季/2-04/run.py
主线用 numpy/scipy/geopandas 自写 OLS、CV、Moran/LISA；sklearn 仅用于 KFold/KBinsDiscretizer（文案口径）。
GeoDa / esda / libpysal 属可选对照（环境前提，未在本机实跑）。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from osgeo import gdal
from scipy import stats
from sklearn.model_selection import KFold
from sklearn.preprocessing import KBinsDiscretizer

EP_DIR = Path(__file__).resolve().parent
REPO_ROOT = next(p for p in (EP_DIR, *EP_DIR.parents) if (p / "数据").is_dir() and (p / "视频文案").is_dir())
sys.path.insert(0, str(REPO_ROOT / "示例" / "_shared"))
import demo_utils as du  # noqa: E402

gdal.UseExceptions()
OUT = EP_DIR / "outputs"
COLUMBUS = REPO_ROOT / "数据/09_社会经济统计/columbus_neighborhoods.gpkg"
NDVI = REPO_ROOT / "数据/03_遥感影像/ndvi_2019_2023_stack.tif"
SEED = 42
PERMS = 999


def ols_fit(X: np.ndarray, y: np.ndarray) -> dict:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    yhat = X @ beta
    resid = y - yhat
    n, p = X.shape
    sse = float((resid ** 2).sum())
    sst = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - sse / sst
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / (n - p)
    sigma2 = sse / (n - p)
    cov = sigma2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    tvals = beta / se
    pvals = 2.0 * (1.0 - stats.t.cdf(np.abs(tvals), df=n - p))
    return {"beta": beta, "se": se, "t": tvals, "p": pvals, "yhat": yhat, "resid": resid, "r2": float(r2), "adj_r2": float(adj_r2),
            "sse": sse, "sst": sst, "n": n, "k": p, "sigma": float(np.sqrt(sigma2))}


def cv_random(X, y, seeds: int = 1) -> dict:
    rmses, r2s = [], []
    out_pred = out_resid = None
    for i in range(seeds):
        seed = SEED if i == 0 else i - 1
        kf = KFold(n_splits=5, shuffle=True, random_state=seed)
        pred = np.zeros(len(y))
        for tr, te in kf.split(X):
            b, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None)
            pred[te] = X[te] @ b
        rmse = float(np.sqrt(((y - pred) ** 2).mean()))
        r2 = float(1.0 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())
        rmses.append(rmse); r2s.append(r2)
        if seed == SEED:
            out_pred, out_resid = pred.copy(), y - pred
    return {"rmse": float(rmses[0]), "r2": float(r2s[0]), "pred": out_pred, "resid": out_resid,
            "scan": {"seeds": seeds, "rmse_min": float(min(rmses)), "rmse_max": float(max(rmses)),
                     "r2_min": float(min(r2s)), "r2_max": float(max(r2s)), "rmse_mean": float(np.mean(rmses)), "r2_mean": float(np.mean(r2s)),
                     "r2_list": [float(v) for v in r2s], "rmse_list": [float(v) for v in rmses]}}


def cv_space_block(X, y, blk: np.ndarray) -> dict:
    pred = np.zeros(len(y)); sst_block = 0.0; block_info = []
    for k in sorted(set(blk.tolist())):
        te = blk == k; tr = ~te
        b, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None)
        pred[te] = X[te] @ b
        sst_block += float(((y[te] - y[te].mean()) ** 2).sum())
        block_info.append({"block": int(k), "n_test": int(te.sum()), "rmse": round(float(np.sqrt(((y[te] - pred[te]) ** 2).mean())), 2)})
    sse = float(((y - pred) ** 2).sum())
    sst_all = float(((y - y.mean()) ** 2).sum())
    return {"rmse": float(np.sqrt(sse / len(y))), "r2_global": float(1.0 - sse / sst_all), "r2_block": float(1.0 - sse / sst_block),
            "pred": pred, "resid": y - pred, "blocks": block_info, "sst_block": sst_block, "sst_global": sst_all}


def queen_rook_weights(geoms) -> tuple[np.ndarray, np.ndarray]:
    n = len(geoms)
    Wq = np.zeros((n, n)); Wr = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            if geoms[i].touches(geoms[j]) or geoms[i].intersects(geoms[j]):
                Wq[i, j] = Wq[j, i] = 1
            inter = geoms[i].intersection(geoms[j])
            if (not inter.is_empty) and inter.geom_type in ("LineString", "MultiLineString") and inter.length > 0:
                Wr[i, j] = Wr[j, i] = 1
    return Wq, Wr


def global_moran_perm(W: np.ndarray, y: np.ndarray, seed: int = SEED, perms: int = PERMS) -> dict:
    z = y - y.mean()
    Wr = W / W.sum(axis=1, keepdims=True)
    I = float((z @ Wr @ z) / (z @ z))
    I_general = float((len(y) / W.sum()) * (z @ W @ z) / (z @ z))
    rng = np.random.default_rng(seed)
    sims = np.empty(perms)
    for t in range(perms):
        zp = rng.permutation(z)
        sims[t] = float((zp @ Wr @ zp) / (zp @ zp))
    p = float((np.sum(np.abs(sims) >= abs(I)) + 1) / (perms + 1))
    return {"I": I, "I_general": I_general, "p": p, "sims": sims, "sim_mean": float(sims.mean()), "sim_sd": float(sims.std(ddof=1)),
            "E_I": -1.0 / (len(y) - 1), "permutations": perms, "seed": seed}


def lisa_conditional(W: np.ndarray, y: np.ndarray, seed: int = SEED, perms: int = PERMS, alpha: float = 0.05) -> dict:
    """经典条件置换 LISA：固定 z_i，从其余 n-1 个值中无放回抽取邻居数个值，双侧 p，alpha=0.05（未做多重比较校正）。"""
    n = len(y); z = y - y.mean(); Wr = W / W.sum(axis=1, keepdims=True)
    Ii = z * (Wr @ z)
    nbrs = [np.where(W[i] > 0)[0] for i in range(n)]
    rng = np.random.default_rng(seed)
    pvals = np.empty(n)
    for i in range(n):
        others = np.setdiff1d(np.arange(n), [i])
        m = len(nbrs[i])
        sims = np.empty(perms)
        for t in range(perms):
            zp = np.zeros(n)
            zp[nbrs[i]] = z[rng.choice(others, m, replace=False)]
            sims[t] = z[i] * (Wr[i] @ zp)
        pvals[i] = (np.sum(np.abs(sims) >= abs(Ii[i])) + 1) / (perms + 1)
    sig = pvals <= alpha
    cl = np.full(n, "ns", dtype=object)
    for i in range(n):
        if sig[i]:
            if Ii[i] > 0:
                cl[i] = "HH" if z[i] > 0 else "LL"
            else:
                cl[i] = "LH" if z[i] < 0 else "HL"
    return {"Ii": Ii, "p": pvals, "cluster": cl, "sig": sig, "alpha": alpha, "seed": seed, "permutations": perms}


def ndvi_stats() -> dict:
    ds = gdal.Open(str(NDVI))
    arr = ds.ReadAsArray().astype("float64")
    rows = []
    for b in range(arr.shape[0]):
        v = arr[b]
        m = v != -9999
        rows.append({"year": 2019 + b, "valid_ratio": round(float(m.mean()), 4), "valid_pct": round(float(m.mean() * 100), 2),
                     "mean": round(float(v[m].mean()), 4), "std": round(float(v[m].std()), 4),
                     "min": round(float(v[m].min()), 3), "max": round(float(v[m].max()), 3)})
    exp_valid = [100.0, 98.88, 96.94, 100.0, 92.69]
    exp_mean = [0.3874, 0.3303, 0.3678, 0.3419, 0.4058]
    for r, ev, em in zip(rows, exp_valid, exp_mean):
        du.check(abs(r["valid_pct"] - ev) < 0.05, f"NDVI {r['year']} 有效比例 {r['valid_pct']}%（预期 {ev}%）")
        du.check(abs(r["mean"] - em) < 0.0006, f"NDVI {r['year']} 均值 {r['mean']}（预期 {em}）")
    du.check(int(arr.shape[0]) == 5 and arr.shape[1:] == (1008, 1159), f"NDVI 堆栈 5×1008×1159（实测 {arr.shape}）")
    du.check(ds.GetRasterBand(1).GetNoDataValue() == -9999, "NDVI NoData = -9999")
    return {"path": "数据/03_遥感影像/ndvi_2019_2023_stack.tif", "shape": list(arr.shape), "rows": rows,
            "note": "单景年度 NDVI（7–9 月，SCL 去云），受物候与残余云影响，不能直接当作严格植被变化检测"}


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    print("== 步骤 1：读取与核对 Columbus 数据 ==")
    g = gpd.read_file(COLUMBUS, layer="columbus")
    du.check(len(g) == 49, f"49 个街区（实测 {len(g)}）")
    du.check(g.geom_type.eq("Polygon").all(), "几何均为 Polygon")
    bounds = [round(float(v), 3) for v in g.total_bounds]
    du.check(bounds == [5.875, 10.789, 11.287, 14.742], f"total_bounds 为局部平面坐标 {bounds}")
    for col in ("POLYID", "NEIG", "HOVAL", "INC", "CRIME", "OPEN", "PLUMB", "DISCBD", "cx_m", "cy_m", "area_km2"):
        du.check(col in g.columns, f"字段含 {col}")
    y = g["CRIME"].values.astype(float)
    X = np.column_stack([np.ones(len(g)), g["INC"].values, g["HOVAL"].values]).astype(float)
    desc = {}
    for col in ("HOVAL", "INC", "CRIME", "OPEN", "PLUMB", "DISCBD", "cx_m", "cy_m", "area_km2"):
        v = g[col].values.astype(float)
        desc[col] = {"min": round(float(v.min()), 3), "max": round(float(v.max()), 3), "mean": round(float(v.mean()), 3), "std": round(float(v.std()), 3)}
    du.check(abs(desc["HOVAL"]["mean"] - 38.436) < 0.005 and abs(desc["INC"]["mean"] - 14.375) < 0.005 and abs(desc["CRIME"]["mean"] - 35.129) < 0.005,
             "均值 HOVAL 38.436、INC 14.375、CRIME 35.129")
    du.check(abs(desc["area_km2"]["mean"] - 43563) < 500, f"area_km2 均值为误投影派生值（{desc['area_km2']['mean']:.0f} km²），不可当真实面积")
    corr_inc_hoval = float(np.corrcoef(g["INC"], g["HOVAL"])[0, 1])
    du.check(round(corr_inc_hoval, 2) == 0.5, f"INC 与 HOVAL 相关 {corr_inc_hoval:.2f}")

    print("== 步骤 2：描述统计与 OLS ==")
    fit = ols_fit(X, y)
    beta, se, tv, pv = fit["beta"], fit["se"], fit["t"], fit["p"]
    du.check(np.allclose(np.round(beta, 3), [68.619, -1.597, -0.274], atol=0.002), f"beta = {np.round(beta, 3).tolist()}")
    du.check(abs(fit["r2"] - 0.552) < 0.001, f"R² = {fit['r2']:.3f}")
    du.check(np.allclose(np.round(tv, 2), [14.49, -4.78, -2.65], atol=0.02), f"t = {np.round(tv, 2).tolist()}")
    du.check(pv[0] < 0.001 and pv[1] < 0.001 and abs(pv[2] - 0.011) < 0.001, f"p = {pv.tolist()}")
    du.check(abs(float(fit["resid"].mean())) < 1e-9, "残差均值 = 0")
    ols_rows = [{"term": name, "coef": round(float(beta[i]), 3), "se": round(float(se[i]), 4), "t": round(float(tv[i]), 2),
                 "p": round(float(pv[i]), 5)} for i, name in enumerate(["intercept", "INC", "HOVAL"])]
    ols_payload = {"n": 49, "k": 3, "r2": round(fit["r2"], 3), "adj_r2": round(fit["adj_r2"], 3), "sigma": round(fit["sigma"], 3),
                   "corr_INC_HOVAL": round(corr_inc_hoval, 3), "descriptive": desc, "terms": ols_rows,
                   "note": "横断面 OLS；系数为在本模型与本数据下的条件相关，不是因果效应；HOVAL 与 INC 相关 0.50 存在共线性。"}
    du.write_json(OUT / "ols_results.json", ols_payload)
    du.write_csv(OUT / "descriptive_stats.csv", [{"variable": k, **v} for k, v in desc.items()])

    print("== 步骤 3：随机 5 折交叉验证 ==")
    cv5 = cv_random(X, y, seeds=1)
    du.check(SEED == 42 and abs(cv5["rmse"] - 12.79) < 0.01 and abs(cv5["r2"] - 0.403) < 0.001,
             f"随机 5 折（seed 42）RMSE {cv5['rmse']:.2f}、R² {cv5['r2']:.3f}")
    scan200 = cv_random(X, y, seeds=200)["scan"]
    scan200["r2_hist"] = scan200["r2_list"]
    du.check(abs(scan200["rmse_min"] - 11.35) < 0.02 and abs(scan200["rmse_max"] - 14.73) < 0.02,
             f"200 种子 RMSE 范围 {scan200['rmse_min']:.2f}–{scan200['rmse_max']:.2f}")
    du.check(abs(scan200["r2_min"] - 0.21) < 0.01 and abs(scan200["r2_max"] - 0.53) < 0.01,
             f"200 种子 R² 范围 {scan200['r2_min']:.2f}–{scan200['r2_max']:.2f}")
    print(f"  5-fold RMSE {cv5['rmse']:.2f}, R2 {cv5['r2']:.3f}; 200-seed R2 {scan200['r2_min']:.2f}-{scan200['r2_max']:.2f}, RMSE {scan200['rmse_min']:.2f}-{scan200['rmse_max']:.2f}")

    print("== 步骤 4：空间分块交叉验证 ==")
    coords = g[["cx_m", "cy_m"]].values.astype(float)
    b = KBinsDiscretizer(n_bins=3, strategy="quantile", encode="ordinal").fit_transform(coords).astype(int)
    blk = b[:, 0] * 3 + b[:, 1]
    sizes = sorted(int((blk == k).sum()) for k in set(blk.tolist()))
    du.check(sizes == [4, 4, 5, 5, 6, 6, 6, 6, 7], f"KBinsDiscretizer 分块大小（排序）{sizes}")
    blk_cv = cv_space_block(X, y, blk)
    du.check(abs(blk_cv["rmse"] - 12.60) < 0.01 and abs(blk_cv["r2_global"] - 0.421) < 0.001 and abs(blk_cv["r2_block"] - 0.117) < 0.001,
             f"空间块 CV RMSE {blk_cv['rmse']:.2f}、R²(全样本均值) {blk_cv['r2_global']:.3f}、R²(块内均值) {blk_cv['r2_block']:.3f}")
    # qcut 对照
    bx = pd.qcut(g["cx_m"], 3, labels=False, duplicates="drop").values
    by = pd.qcut(g["cy_m"], 3, labels=False, duplicates="drop").values
    blk_q = bx * 3 + by
    q_cv = cv_space_block(X, y, blk_q)
    du.check(abs(q_cv["rmse"] - 12.67) < 0.02 and abs(q_cv["r2_global"] - 0.414) < 0.002,
             f"qcut 对照 RMSE {q_cv['rmse']:.2f}、R² {q_cv['r2_global']:.3f}")
    print(f"  block RMSE {blk_cv['rmse']:.2f}, R2_global {blk_cv['r2_global']:.3f}, R2_block {blk_cv['r2_block']:.3f}; qcut {q_cv['rmse']:.2f}/{q_cv['r2_global']:.3f}")
    du.write_json(OUT / "cv_results.json", {
        "random_5fold_seed42": {"rmse": round(cv5["rmse"], 3), "r2": round(cv5["r2"], 4), "fold": "KFold(n_splits=5, shuffle=True, random_state=42)", "n": 49},
        "seed_scan_200": {k: round(v, 4) if isinstance(v, float) else v for k, v in scan200.items()},
        "spatial_block_KBinsDiscretizer": {"rmse": round(blk_cv["rmse"], 3), "r2_global": round(blk_cv["r2_global"], 4), "r2_block": round(blk_cv["r2_block"], 4),
                                           "block_sizes_sorted": sizes, "blocks": blk_cv["blocks"],
                                           "blocking": "KBinsDiscretizer(n_bins=3, strategy='quantile', encode='ordinal') 对 cx_m, cy_m；blk = b0*3+b1",
                                           "sst_block": round(blk_cv["sst_block"], 1), "sst_global": round(blk_cv["sst_global"], 1)},
        "spatial_block_qcut_comparison": {"rmse": round(q_cv["rmse"], 3), "r2_global": round(q_cv["r2_global"], 4),
                                          "block_sizes_sorted": sorted(int((blk_q == k).sum()) for k in set(blk_q.tolist())),
                                          "note": "pd.qcut(cx_m,3)/qcut(cy_m,3) 按位置等分，首块 8 个街区；与 KBinsDiscretizer 结果略有差异，报告写清实现"},
    })
    du.write_csv(OUT / "cv_block_details.csv", blk_cv["blocks"])

    print("== 步骤 5：LISA 与分组对比（探索性） ==")
    Wq, Wr = queen_rook_weights(list(g.geometry))
    du.check(int(Wq.sum()) == 236 and int(Wr.sum()) == 200, f"queen 有向邻接 {int(Wq.sum())}、rook {int(Wr.sum())}")
    du.check(int((Wq.sum(1) == 0).sum()) == 0 and int((Wr.sum(1) == 0).sum()) == 0, "queen/rook 均无孤立点")
    du.check(np.diag(Wq).sum() == 0 and np.diag(Wr).sum() == 0, "邻接矩阵对角线为 0")
    gm = global_moran_perm(Wq, y, seed=SEED)
    du.check(round(gm["I"], 4) == 0.5002 and abs(gm["p"] - 0.001) < 1e-9, f"CRIME queen 全局 I={gm['I']:.4f}、p={gm['p']:.3f}")
    en = gm["sims"]
    lisa = lisa_conditional(Wq, y, seed=SEED)
    cl = lisa["cluster"]
    counts = {k: int((cl == k).sum()) for k in ("HH", "LL", "LH", "HL", "ns")}
    hh = cl == "HH"
    inc_hh, inc_rest = g.loc[hh, "INC"].astype(float), g.loc[~hh, "INC"].astype(float)
    hov_hh, hov_rest = g.loc[hh, "HOVAL"].astype(float), g.loc[~hh, "HOVAL"].astype(float)
    welch_inc = stats.ttest_ind(inc_hh, inc_rest, equal_var=False)
    welch_hov = stats.ttest_ind(hov_hh, hov_rest, equal_var=False)
    lisa_df = pd.DataFrame({"POLYID": g["POLYID"].astype(int).values, "NEIG": g["NEIG"].values, "CRIME": np.round(y, 3),
                            "z_CRIME": np.round(y - y.mean(), 3), "Ii": np.round(lisa["Ii"], 2), "p_perm": np.round(lisa["p"], 3),
                            "cluster": cl, "INC": np.round(g["INC"].values, 3), "HOVAL": np.round(g["HOVAL"].values, 3)})
    lisa_df.to_csv(OUT / "lisa_results.csv", index=False, encoding="utf-8-sig")
    lisa_payload = {
        "cluster_counts": counts,
        "hh_polyids": sorted(int(v) for v in g.loc[hh, "POLYID"].tolist()),
        "ll_polyids": sorted(int(v) for v in g.loc[cl == "LL", "POLYID"].tolist()),
        "lh_polyids": sorted(int(v) for v in g.loc[cl == "LH", "POLYID"].tolist()),
        "hl_polyids": sorted(int(v) for v in g.loc[cl == "HL", "POLYID"].tolist()),
        "hh_crime_range": [round(float(y[hh].min()), 2), round(float(y[hh].max()), 2)],
        "hh_mean_INC": round(float(inc_hh.mean()), 2), "rest_mean_INC": round(float(inc_rest.mean()), 2),
        "welch_INC_p": round(float(welch_inc.pvalue), 6), "welch_INC_t": round(float(welch_inc.statistic), 3),
        "hh_mean_HOVAL": round(float(hov_hh.mean()), 2), "rest_mean_HOVAL": round(float(hov_rest.mean()), 2),
        "welch_HOVAL_p": round(float(welch_hov.pvalue), 6), "welch_HOVAL_t": round(float(welch_hov.statistic), 3),
        "permutations": PERMS, "seed": SEED, "alpha": 0.05,
        "multiple_comparison": "49 次局部检验未做多重比较校正；探索性结果，不同置换实现可能略有差异",
        "expected_from_script": {"HH": 7, "LL": 3, "LH": 1, "ns": 38, "note": "文案参考值；本示例采用经典条件置换（固定 z_i，从其余 n-1 个值无放回抽邻居数个值），实测 HH=10/LL=3/LH=1/ns=35，差异如实报告，不硬凑。"},
    }
    du.write_json(OUT / "lisa_results.json", lisa_payload)
    du.write_json(OUT / "global_moran_crime.json", {
        "i": round(gm["I"], 4), "i_general": round(gm["I_general"], 4), "p_two_sided": round(gm["p"], 3),
        "permutations": PERMS, "seed": SEED, "sim_mean": round(gm["sim_mean"], 4), "sim_sd": round(gm["sim_sd"], 4),
        "E_I": round(gm["E_I"], 4), "S0": int(Wq.sum()), "n": 49,
        "note": "逐变量独立 default_rng(42) 的 999 次二次型置换（对置换后的 z 重算 I，再与原 I 比较）；该口径复现文案 p 值。",
    })
    print(f"  LISA: {counts}; HH POLYID {lisa_payload['hh_polyids']}; HH INC {lisa_payload['hh_mean_INC']} vs {lisa_payload['rest_mean_INC']} (Welch p={lisa_payload['welch_INC_p']})")

    print("== 步骤 6：NDVI 时序不确定性补充 ==")
    nd = ndvi_stats()
    du.write_json(OUT / "ndvi_stats.json", nd)

    write_report(ols_payload, cv5, scan200, blk_cv, q_cv, gm, lisa_payload, nd)

    print("== 生成图件 ==")
    make_diagnostics(y, fit, cv5, blk_cv)
    make_blocks_lisa(g, blk, cl)
    make_cv_comparison(fit, cv5, scan200, blk_cv, q_cv)
    make_ndvi(nd)

    summary = {
        "episode": "2-04", "generated_at": datetime.now().isoformat(timespec="seconds"),
        "n": 49, "bounds_local": bounds, "crs_note": "源数据标 EPSG:4326 但坐标为局部平面（5.875–11.287 × 10.789–14.742），不可当经纬度或做位置图；cx_m/cy_m/area_km2 为误投影派生列，不用于距离/面积/质心。",
        "descriptive": desc, "corr_INC_HOVAL": round(corr_inc_hoval, 3),
        "ols": {"beta": [round(float(v), 3) for v in beta], "se": [round(float(v), 4) for v in se], "t": [round(float(v), 2) for v in tv],
                "p": [round(float(v), 5) for v in pv], "r2_in_sample": round(fit["r2"], 3), "adj_r2": round(fit["adj_r2"], 3)},
        "cv_random_5fold": {"rmse": round(cv5["rmse"], 2), "r2": round(cv5["r2"], 3), "seed": 42},
        "cv_seed_scan_200": {k: round(v, 4) if isinstance(v, float) else v for k, v in scan200.items()},
        "cv_spatial_block": {"rmse": round(blk_cv["rmse"], 2), "r2_global_mean_baseline": round(blk_cv["r2_global"], 3),
                             "r2_block_mean_baseline": round(blk_cv["r2_block"], 3), "block_sizes_sorted": sizes},
        "cv_spatial_block_qcut": {"rmse": round(q_cv["rmse"], 2), "r2_global": round(q_cv["r2_global"], 3)},
        "global_moran_crime_queen": {"I": round(gm["I"], 4), "p": round(gm["p"], 3), "permutations": PERMS, "seed": SEED,
                                     "sim_mean": round(gm["sim_mean"], 4), "sim_sd": round(gm["sim_sd"], 4)},
        "lisa": lisa_payload,
        "ndvi": nd,
        "report_check": {"exit_code": None, "output": "outputs/report_check_output.txt"},
        "notes": ["LISA 为探索性未校正结果，与文案参考 HH=7 不同（本实现 HH=10），已如实说明", "LISA 双变量对比以本实现 HH 名单为准", "NDVI 为单景年度值，不能直接当严格植被变化"],
        "outputs": ["outputs/summary.json", "outputs/ols_results.json", "outputs/descriptive_stats.csv", "outputs/cv_results.json",
                    "outputs/cv_block_details.csv", "outputs/lisa_results.csv", "outputs/lisa_results.json", "outputs/global_moran_crime.json",
                    "outputs/ndvi_stats.json", "outputs/report.md", "outputs/report_check_output.txt", "outputs/diagnostics.png",
                    "outputs/spatial_blocks_lisa.png", "outputs/cv_comparison.png", "outputs/ndvi_uncertainty.png"],
        "elapsed_s": round(time.time() - t0, 2), "checks": {"all_passed": True},
    }
    du.write_json(OUT / "summary.json", summary)

    print("== 运行历史报告检查 report_check.py ==")
    env = os.environ.copy(); env["PYTHONIOENCODING"] = "utf-8"
    rc = subprocess.run([sys.executable, str(EP_DIR / "report_check.py")], cwd=str(REPO_ROOT), env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    rc_out = (rc.stdout or "") + ("\n[stderr]\n" + rc.stderr if rc.stderr.strip() else "")
    du.write_text(OUT / "report_check_output.txt", rc_out.replace(str(REPO_ROOT), "."))
    print(rc_out.strip())
    du.check(rc.returncode == 0, "report_check.py 通过（含不可推断/局限小节、无因果化越界词）")
    summary["report_check"] = {"exit_code": rc.returncode, "output": "outputs/report_check_output.txt"}
    summary["elapsed_s"] = round(time.time() - t0, 2)
    du.write_json(OUT / "summary.json", summary)

    print("== 运行 pytest ==")
    pt = subprocess.run([sys.executable, "-m", "pytest", str(EP_DIR / "tests"), "-q"], cwd=str(REPO_ROOT), env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    pout = (pt.stdout or "") + ("\n[stderr]\n" + pt.stderr if pt.stderr.strip() else "")
    du.write_text(OUT / "pytest_output.txt", pout.replace(str(REPO_ROOT), "."))
    print(pout.strip())
    du.check(pt.returncode == 0, "pytest 通过")
    summary["tests"] = {"command": "python -m pytest 示例/第二季/2-04/tests -q", "result": "passed", "output": "outputs/pytest_output.txt"}
    summary["outputs"].append("outputs/pytest_output.txt")
    summary["elapsed_s"] = round(time.time() - t0, 2)
    du.write_json(OUT / "summary.json", summary)
    print(f"SUMMARY -> {(OUT / 'summary.json').as_posix()}  ({time.time() - t0:.1f}s)")
    return 0

def make_diagnostics(y, fit, cv5, blk_cv) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.4), gridspec_kw={"wspace": 0.28})
    ax = axes[0]
    ax.scatter(fit["yhat"], y, s=26, c="#2b6cb0", edgecolors="white", linewidths=0.4, label="样本内拟合（OLS）")
    lim = [min(y.min(), fit["yhat"].min()) - 3, max(y.max(), fit["yhat"].max()) + 3]
    ax.plot(lim, lim, color="#d62828", lw=1.2, linestyle="--", label="y = ŷ")
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("预测 CRIME（OLS，样本内）"); ax.set_ylabel("实际 CRIME")
    ax.set_title(f"样本内拟合：R² = {fit['r2']:.3f}", fontsize=11)
    ax.legend(fontsize=8, loc="upper left")
    ax = axes[1]
    ax.scatter(fit["yhat"], fit["resid"], s=26, c="#805ad5", edgecolors="white", linewidths=0.4)
    ax.axhline(0, color="#666666", lw=1.0, linestyle="--")
    ax.set_xlabel("预测 CRIME（样本内）"); ax.set_ylabel("残差 y − ŷ")
    ax.set_title("残差 vs 预测（样本内）", fontsize=11)
    ax.text(0.02, 0.96, f"残差均值 {fit['resid'].mean():.4f}\n残差 SD {fit['resid'].std():.2f}", transform=ax.transAxes, va="top", fontsize=8.5,
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="none"))
    ax = axes[2]
    ax.scatter(y, cv5["pred"], s=26, c="#1b9e77", edgecolors="white", linewidths=0.4, label="随机 5 折（seed 42）")
    ax.scatter(y, blk_cv["pred"], s=26, c="#d95f02", marker="^", edgecolors="white", linewidths=0.3, label="空间块 3×3 留一")
    ax.plot(lim, lim, color="#666666", lw=1.0, linestyle="--")
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("实际 CRIME"); ax.set_ylabel("样本外预测 CRIME")
    ax.set_title("样本外预测：随机 CV vs 空间块 CV", fontsize=11)
    ax.legend(fontsize=8, loc="upper left")
    fig.suptitle("2-04 Columbus 49 街区 CRIME 模型诊断（样本内与样本外）", fontsize=13.5, y=1.02)
    du.add_figure_note(fig, "数据：GeoDa Columbus 49 街区（1980 年口径，教学研究使用，引用 Anselin 1988）；坐标为局部平面坐标，非地理位置｜ 仅教学示意，不作因果或政策推断", y=-0.04, fontsize=7.5)
    du.save_fig(fig, OUT / "diagnostics.png", dpi=140)


def make_blocks_lisa(g, blk, cl) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.6), gridspec_kw={"wspace": 0.18})
    ax = axes[0]
    colors = ["#e8f1fa", "#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c", "#bdbdbd", "#8c8c8c"]
    for k in sorted(set(blk.tolist())):
        sub = g[blk == k]
        sub.plot(ax=ax, color=colors[k % len(colors)], edgecolor="#555555", linewidth=0.4)
        c = sub.geometry.centroid
        ax.text(c.x.mean(), c.y.mean(), f"块{k}\nn={int((blk == k).sum())}", ha="center", va="center", fontsize=7.5, color="#222222")
    ax.set_title("空间分块 3×3（KBinsDiscretizer 分位边界；块大小 4–7）", fontsize=11)
    ax.set_xlabel("局部平面 X（非经纬度，不可定位）", fontsize=8.5); ax.set_ylabel("局部平面 Y（非经纬度，不可定位）", fontsize=8.5)
    ax.tick_params(labelsize=7)
    ax = axes[1]
    g.plot(ax=ax, color="#eeeeee", edgecolor="#888888", linewidth=0.4)
    cmap = {"HH": "#d62828", "LL": "#1d4ed8", "LH": "#f59e0b", "HL": "#7c3aed", "ns": "#c7c7c7"}
    labels = {"HH": "HH 高-高", "LL": "LL 低-低", "LH": "LH 低-高", "HL": "HL 高-低", "ns": "不显著"}
    for k in ("ns", "HH", "LL", "LH", "HL"):
        sub = g[cl == k]
        if len(sub):
            sub.plot(ax=ax, color=cmap[k], edgecolor="#444444", linewidth=0.35, label=f"{labels[k]}（{int((cl == k).sum())}）")
    for _, row in g.iterrows():
        c = row.geometry.centroid
        if cl[_] in ("HH", "LL", "LH", "HL"):
            ax.text(c.x, c.y, str(int(row["POLYID"])), ha="center", va="center", fontsize=6.5, color="white" if cl[_] in ("HH", "LL") else "#111111")
    ax.set_title("LISA 聚类（CRIME，queen，条件置换 999 次，p≤0.05，未校正）", fontsize=11)
    ax.set_xlabel("局部平面 X（非经纬度，不可定位）", fontsize=8.5); ax.set_ylabel("局部平面 Y（非经纬度，不可定位）", fontsize=8.5)
    ax.tick_params(labelsize=7)
    ax.legend(fontsize=7.8, loc="lower right", framealpha=0.92)
    fig.suptitle("2-04 空间块交叉验证与探索性 LISA（局部平面示意，不作真实位置图）", fontsize=13, y=1.02)
    du.add_figure_note(fig, "数据：GeoDa Columbus 49 街区（1980，教学研究使用；引用 Anselin 1988）；坐标 5.875–11.287 × 10.789–14.742 为局部平面坐标，不是经纬度｜ LISA 未做多重比较校正，仅探索性", y=-0.03, fontsize=7.4)
    du.save_fig(fig, OUT / "spatial_blocks_lisa.png", dpi=140)


def make_cv_comparison(fit, cv5, scan200, blk_cv, q_cv) -> None:
    plt, font = du.setup_matplotlib()
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.6), gridspec_kw={"wspace": 0.25, "width_ratios": [1.05, 1.0]})
    ax = axes[0]
    names = ["样本内 OLS\n(R², n=49)", "随机 5 折\n(seed 42)", "空间块 3×3\n(全样本均值基准)", "空间块 3×3\n(块内均值基准)"]
    vals = [fit["r2"], cv5["r2"], blk_cv["r2_global"], blk_cv["r2_block"]]
    cols = ["#4a5568", "#1b9e77", "#d95f02", "#7570b3"]
    bars = ax.bar(names, vals, color=cols, width=0.6)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=9)
    ax.set_ylim(0, 0.7); ax.set_ylabel("R²")
    ax.set_title("三种证据口径的 R² 对比（口径不同不可混用）", fontsize=11)
    ax.tick_params(axis="x", labelsize=8)
    ax = axes[1]
    ax.hist(scan200["r2_hist"], bins=24, color="#90cdf4", edgecolor="white", label="200 个随机种子的 5 折 R²")
    ax.axvline(cv5["r2"], color="#d62828", lw=1.6, label=f"seed 42：R² = {cv5['r2']:.3f}")
    ax.axvline(scan200["r2_min"], color="#555555", ls="--", lw=1.0, label=f"范围 {scan200['r2_min']:.2f}–{scan200['r2_max']:.2f}")
    ax.axvline(scan200["r2_max"], color="#555555", ls="--", lw=1.0)
    ax.set_xlabel("随机 5 折 R²"); ax.set_ylabel("种子数")
    ax.set_title("随机 5 折对种子敏感（KFold shuffle, seeds 0–199）", fontsize=11)
    ax.legend(fontsize=7.8, loc="upper left")
    fig.suptitle("2-04 样本内、随机 CV 与空间块 CV：模型解释力随验证方式下降", fontsize=13.2, y=1.02)
    du.add_figure_note(fig, "数据：GeoDa Columbus 49 街区（1980 年口径，教学研究使用，引用 Anselin 1988）｜ 空间块用 KBinsDiscretizer(n_bins=3, strategy='quantile')；RMSE 与 R² 详见 outputs/cv_results.json", y=-0.04, fontsize=7.5)
    du.save_fig(fig, OUT / "cv_comparison.png", dpi=140)


def make_ndvi(nd) -> None:
    plt, font = du.setup_matplotlib()
    rows = nd["rows"]
    years = [r["year"] for r in rows]
    means = [r["mean"] for r in rows]
    stds = [r["std"] for r in rows]
    valid = [r["valid_pct"] for r in rows]
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.2), gridspec_kw={"wspace": 0.3})
    ax = axes[0]
    ax.errorbar(years, means, yerr=stds, fmt="o-", color="#2f855a", ecolor="#a0aec0", elinewidth=1.0, capsize=3, label="均值 ± 1 SD")
    for x_, m_ in zip(years, means):
        ax.annotate(f"{m_:.4f}", (x_, m_), textcoords="offset points", xytext=(0, 9), ha="center", fontsize=7.8)
    ax.set_xticks(years); ax.set_xlabel("年份"); ax.set_ylabel("有效像元 NDVI 均值")
    ax.set_title("2019–2023 年度单景 NDVI：均值与标准差", fontsize=10.8)
    ax.legend(fontsize=8, loc="lower right")
    ax = axes[1]
    bars = ax.bar([str(y_) for y_ in years], valid, color=["#90cdf4" if v >= 99 else "#f6ad55" for v in valid], width=0.6)
    for b, v in zip(bars, valid):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.2f}%", ha="center", va="bottom", fontsize=8)
    ax.set_ylim(85, 103); ax.set_ylabel("有效像元比例（%）"); ax.set_xlabel("年份")
    ax.set_title("去云后有效像元比例：2023 年仅 92.69%", fontsize=10.8)
    fig.suptitle("2-04 时序不确定性补充：NDVI 单景年度值受物候与残余云影响", fontsize=12.5, y=1.02)
    du.add_figure_note(fig, "数据：Copernicus Sentinel-2 L2A 年度 NDVI 堆栈（2019–2023，免费开放，需署名；SCL 去云）｜ 单景年度值不能直接当作严格植被变化检测", y=-0.04, fontsize=7.5)
    du.save_fig(fig, OUT / "ndvi_uncertainty.png", dpi=140)


def write_report(ols, cv5, scan, blk, q_cv, gm, lisa, nd) -> None:
    b = ols["terms"]
    hh_inc, rest_inc = lisa["hh_mean_INC"], lisa["rest_mean_INC"]
    hh_hov, rest_hov = lisa["hh_mean_HOVAL"], lisa["rest_mean_HOVAL"]
    nd_rows = nd["rows"]
    nd_txt = "；".join(f"{r['year']} {r['mean']:.4f}（有效 {r['valid_pct']:.2f}%）" for r in nd_rows)
    text = f"""# 2-04 分析报告：Columbus 街区犯罪率的横断面模型与不确定性

> **数据范围与年份**：美国俄亥俄州哥伦布市 49 个街区，1980 年普查/犯罪统计口径（GeoDa Columbus 教学数据；引用 Anselin 1988）。坐标为局部平面坐标（5.875–11.287 × 10.789–14.742），不是经纬度，不作位置图；`cx_m`/`cy_m`/`area_km2` 为误投影派生列，仅用于空间分块，不用于真实距离/面积。
>
> **研究问题（一句话）**：在 1980 年 Columbus 的 49 个街区中，收入（INC）与房价（HOVAL）同犯罪率（CRIME）在本横断面样本内呈何种关联？这种关联在未见过的街区上还有多少解释力？

## 1. 方法与结果

**描述统计**：CRIME 均值 35.129（0.178–68.892）；INC 均值 14.375 千美元（4.477–31.07）；HOVAL 均值 38.436 千美元（17.9–96.4）；INC 与 HOVAL 的 Pearson 相关 0.50（共线性需注意）。

**样本内 OLS**（CRIME ~ INC + HOVAL，n=49）：截距 {b[0]['coef']}（t={b[0]['t']}，p<0.001）；INC 系数 {b[1]['coef']}/千美元（t={b[1]['t']}，p<0.001）；HOVAL 系数 {b[2]['coef']}/千美元（t={b[2]['t']}，p={b[2]['p']:.3f}）；样本内 R² = {ols['r2']:.3f}（调整 R² {ols['adj_r2']:.3f}），残差均值 0，σ ≈ {ols['sigma']:.2f}。按本模型口径，INC 每高 1 千美元、CRIME 平均低约 1.60；HOVAL 控制后每高 1 千美元、CRIME 平均低约 0.27。

**随机 5 折交叉验证**（KFold shuffle，seed 42）：RMSE {cv5['rmse']:.2f}，R² {cv5['r2']:.3f}。换 200 个随机种子（0–199）重跑，R² 在 {scan['r2_min']:.2f}–{scan['r2_max']:.2f}、RMSE 在 {scan['rmse_min']:.2f}–{scan['rmse_max']:.2f} 波动，因此只报“seed 42 的 0.403”会掩盖随机切分的不确定性，必须同时报种子与范围。

**空间分块交叉验证**（KBinsDiscretizer 3×3 分位边界，块大小 {sorted(int(x['n_test']) for x in blk['blocks'])}，每折整块留出、其余 8 块训练）：RMSE {blk['rmse']:.2f}；按全样本均值基准 R² = {blk['r2_global']:.3f}；按各测试块自身均值基准 R² = {blk['r2_block']:.3f}。换 `pd.qcut` 等分实现，块大小不同（首块 8 个街区），RMSE {q_cv['rmse']:.2f}、R²（全样本均值基准）{q_cv['r2_global']:.3f}——报告必须写明分箱函数，不能只写“按三分位切块”。

**三种证据并列**：样本内 R² 0.552 → 随机 5 折 R² 0.403 → 空间块 R² 0.421（全样本均值基准）/ 0.117（块内均值基准）。样本内拟合最好；一旦要求预测“未见过的新街区”，解释力明显下降；空间块按块内自身均值基准时，模型能解释的块内差异只剩约 12%，说明对地理上邻近街区的预测能力有限。

## 2. 空间依赖与分组对比（探索性）

全局 Moran's I（queen，行标准化，999 次二次型置换，seed 42）：CRIME I = {gm['I']:.4f}，双侧 p = {gm['p']:.3f}，置换零分布均值 {gm['sim_mean']:.4f}、SD {gm['sim_sd']:.4f}，说明相邻街区犯罪率存在正向空间自相关，独立同分布假设并不稳妥。

LISA（经典条件置换，queen，999 次，p≤0.05，未做多重比较校正）：HH {lisa['cluster_counts']['HH']}、LL {lisa['cluster_counts']['LL']}、LH {lisa['cluster_counts']['LH']}、HL {lisa['cluster_counts']['HL']}、不显著 {lisa['cluster_counts']['ns']}。HH 街区 POLYID 为 {lisa['hh_polyids']}，CRIME 范围 {lisa['hh_crime_range'][0]}–{lisa['hh_crime_range'][1]}。分组对比（以本实现 HH 名单为准）：HH 平均 INC {hh_inc} 千美元 vs 其余 {rest_inc} 千美元（Welch p = {lisa['welch_INC_p']:.4f}）；HH 平均 HOVAL {hh_hov} vs 其余 {rest_hov}（Welch p = {lisa['welch_HOVAL_p']:.3f}）。这仅是探索性分组差异，未做多重比较校正，不能当作定论。

> 口径差异说明：文案参考值 LISA 为 HH 7 / LL 3 / LH 1 / ns 38（HH 名单 11/15/16/25/28/29/30）。本示例按“固定 z_i、从其余 n-1 个街区无放回抽邻居数个值做 999 次条件置换、双侧 p≤0.05”实现，实测 HH {lisa['cluster_counts']['HH']} / LL {lisa['cluster_counts']['LL']} / LH {lisa['cluster_counts']['LH']} / ns {lisa['cluster_counts']['ns']}，HH 名单 {lisa['hh_polyids']}；文案已注明“LISA 探索：未做多重比较校正，不同实现可能不同”，本报告如实采用本实现结果，不硬凑参考值。

**NDVI 时序不确定性（补充数据）**：2019–2023 年度单景 NDVI 均值依次为 {nd_txt}，对应 5 年单景物候、残余云与阴影使有效像元比例与均值都不稳定（如 2023 年有效比例仅 92.69%），不能直接当作严格植被变化检测，也不用于上述横断面模型。

## 3. 结论（证据强度分级）

- **较有把握（本样本内）**：在本数据（49 个街区、1980 年口径）与当前模型下，INC、HOVAL 与 CRIME 呈负相关（INC 系数 {b[1]['coef']}，p<0.001；HOVAL 系数 {b[2]['coef']}，p={b[2]['p']:.3f}）；HOVAL 与 INC 相关 0.50，系数大小不能单独解释为独立效应。
- **有限把握（样本外）**：随机 5 折 R² ≈ {cv5['r2']:.3f}、RMSE ≈ {cv5['rmse']:.2f}；空间块按块内均值基准 R² ≈ {blk['r2_block']:.3f}，对未见过区域的解释力有限，且 R² 数值取决于基准口径。
- **仅探索性**：CRIME 全局空间自相关（I={gm['I']:.4f}，p={gm['p']:.3f}）提示残差空间依赖；LISA HH 与其余街区在 INC/HOVAL 上的差异只用于提示后续假设，未经校正与外部验证。

## 4. 不可推断事项与局限（如果错了，最可能错在哪）

**不可推断事项**：
- 不能推断“提高收入或房价会减少犯罪”（因果方向、遗漏变量、反向因果与政策响应均未识别）；横断面相关不是因果，回归系数不是政策弹性。
- 不能把 1980 年美国哥伦布 49 个街区的关系外推到 2026 年、成都或其他城市；样本量小（n=49），且为单一时间截面。
- 不能由全局 Moran's I 或 LISA 定位“高犯罪热点”或推断“贫困环境造成高犯罪”；局部指标未做多重比较校正，且空间自相关可源于遗漏变量或空间错配。
- 不能把 HOVAL、INC 同时显著解读为两者独立作用：二者相关 0.50，共线性会放大系数的不稳定性。

**如果错了，最可能错在哪**：
1. **函数形式与遗漏变量**：只用线性 INC、HOVAL 两项，缺少街区面积、建筑密度、就业、人口结构等变量，遗漏变量偏误可能主导系数。
2. **空间依赖未建模**：OLS 残差存在空间自相关（Moran's I 0.50），标准误与 p 值可能偏乐观；本报告未使用空间滞后/误差模型。
3. **交叉验证口径**：随机 5 折会因相邻街区相似而抬高表现；空间块 CV 结果对分箱实现与块大小敏感（KBinsDiscretizer 与 qcut 已验证不同）。
4. **数据口径与测量**：1980 年普查口径、街区边界与犯罪统计来源的历史差异；CRIME 为每千人入室盗窃+车辆盗窃率，不能代表全部犯罪。

> 复算与自检：`python 示例/第二季/2-04/report_check.py` 校验样本量、三种 R² 口径与“不可推断/局限”小节，并审计因果化措辞；数字与 `outputs/summary.json`、`ols_results.json`、`cv_results.json`、`lisa_results.json` 一致。
"""
    du.write_text(OUT / "report.md", text)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    sys.exit(main())