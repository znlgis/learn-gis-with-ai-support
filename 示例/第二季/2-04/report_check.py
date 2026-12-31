# -*- coding: utf-8 -*-
"""2-04 报告自检：样本量、三种 R² 口径、边界小节、因果化措辞审计。

运行（任意 cwd）：python 示例/第二季/2-04/report_check.py
退出码 0 表示全部通过；非 0 打印具体缺失/违规项。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

EP_DIR = Path(__file__).resolve().parent
OUT = EP_DIR / "outputs"
CAUSAL_WORDS = ["导致", "证明", "必然", "一定"]
REQUIRED_PHRASES = ["不可推断", "局限", "n=49", "0.552", "0.403", "0.421", "0.117", "1980", "EPSG"]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    report_path = OUT / "report.md"
    summary_path = OUT / "summary.json"
    problems: list[str] = []
    if not report_path.is_file():
        print("FAIL: 缺少 outputs/report.md")
        return 1
    report = report_path.read_text(encoding="utf-8")
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    # 1) 样本量与年份
    if "49" not in report or "1980" not in report:
        problems.append("报告未写清样本量 49 与年份 1980")
    # 2) 三种 R² 口径
    for key, phrase in (("in_sample", "0.552"), ("random_cv", "0.403"), ("block_global", "0.421"), ("block_local", "0.117")):
        if phrase not in report:
            problems.append(f"报告缺少 R² 口径数字 {phrase}（{key}）")
    if not summary:
        problems.append("缺少 outputs/summary.json")
    else:
        got = [summary["ols"]["r2_in_sample"], summary["cv_random_5fold"]["r2"], summary["cv_spatial_block"]["r2_global_mean_baseline"], summary["cv_spatial_block"]["r2_block_mean_baseline"]]
        if [round(float(v), 3) for v in got] != [0.552, 0.403, 0.421, 0.117]:
            problems.append(f"summary 与报告口径不一致: {got}")
    # 3) 不可推断/局限小节
    if "不可推断" not in report or "局限" not in report:
        problems.append("缺少“不可推断/局限”小节")
    # 4) 因果化措辞审计
    hits = []
    for w in CAUSAL_WORDS:
        for m in re.finditer(w, report):
            start = max(0, m.start() - 12); end = min(len(report), m.end() + 12)
            hits.append((w, report[start:end].replace("\n", " ")))
    # 5) 边界关键词
    for kw in ("1980", "49", "不能", "外推", "多重比较"):
        if kw not in report:
            problems.append(f"报告缺少边界关键词: {kw}")
    print(f"report_check: report_chars={len(report)} n=49 R2=[0.552(in-sample), 0.403(random 5-fold), 0.421(block/global), 0.117(block/local)]")
    print(f"report_check: 不可推断/局限小节={'OK' if ('不可推断' in report and '局限' in report) else 'MISSING'}")
    print(f"report_check: 因果化词审计 {CAUSAL_WORDS} 命中 {len(hits)} 处")
    for w, ctx in hits:
        print(f"  - [{w}] …{ctx}…")
    if hits:
        problems.append(f"报告出现因果化措辞: {hits}")
    for p in problems:
        print("FAIL:", p)
    if problems:
        return 1
    print("report_check: PASS（样本量、三种 R² 口径、不可推断/局限小节、因果词审计均通过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
