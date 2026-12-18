"""Per-airport scores, reliability and absolute bootstrap CIs for baseline vs recommended model.

Usage:  python3 -I summarize.py DATA_DIR [N_BOOT]
Reads DATA_DIR/results/test_predictions.csv and twoway_predictions.csv (from run_experiments.py / extra_checks.py).
"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import run_experiments as R

B = "B0 baseline: best_match raw night means (5 vars), LR"
out = {}
for fname, label in [("test_predictions.csv", "test 2025-26 (train 2024-25), LOAO"),
                     ("twoway_predictions.csv", "two-way pooled 2024-25 + 2025-26, LOAO")]:
    P = pd.read_csv(R.DATA / "results" / fname)
    print("\n==", label)
    for name in [B, R.REC]:
        m = P[name].notna(); y = P.loc[m, "dense"].values; p = P.loc[m, name].values; dates = P.loc[m, "night"].values
        res = {"n": int(m.sum()), "fog": int(y.sum())}
        for lab, t in [("watch", R.WATCH), ("likely", R.LIKELY)]:
            s = R.scores(y, (p >= t).astype(int)); ci = R.boot_ci(y, p, dates, t)
            res[lab] = {k: round(float(v), 3) for k, v in s.items()}
            res[lab + "_ci95"] = {k: [round(float(a), 3), round(float(b), 3)] for k, (a, b) in ci.items()}
        res["brier"] = round(float(np.mean((p - y) ** 2)), 4)
        res["auc"] = round(float(R.roc_auc_score(y, p)), 3)
        res["reliability"] = R.reliability(y, p)
        res["per_airport_watch_POD_FAR_fog"] = {a: [round(R.scores(P.loc[m & (P.airport == a), "dense"].values, (P.loc[m & (P.airport == a), name].values >= R.WATCH).astype(int))[k], 2) for k in ("POD", "FAR")] + [int(P.loc[m & (P.airport == a), "dense"].sum())] for a in R.AIRPORTS}
        out[f"{label} | {name}"] = res
        print(" ", name); print(json.dumps(res, indent=1))
(R.DATA / "results" / "summary.json").write_text(json.dumps(out, indent=1))
