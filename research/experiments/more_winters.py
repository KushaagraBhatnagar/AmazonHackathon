"""More training winters for the full model: Historical-Forecast best_match inputs for winters 2022-23 and 2023-24
(stitched short-lead, VILK missing) + Previous-Runs 2024-25, tested on Previous-Runs 2025-26 (LOAO).
Usage: python3 -I more_winters.py DATA_DIR [N_BOOT]"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import run_experiments as R

d = R.d.copy()
for v in ["T", "Td", "RH", "CC", "W"]:
    d[f"mix_{v}"] = d[f"prev_bm_{v}"]
    old = d.winter.isin([2022, 2023])
    d.loc[old, f"mix_{v}"] = d.loc[old, f"hist_bm_{v}"]
obs = ["o18_dpd", "o18_wind", "o_dpd_trend3h", "o18_vis_km", "prev_logvis"]
print("training rows with forecast per winter:", d.dropna(subset=["mix_RH"]).groupby("winter").size().to_dict())
res = {}
for name, feats, wins in [("R compact, train 2024-25", [f"mix_{v}" for v in ["T", "Td", "RH", "CC"]] + obs, (2024,)),
                          ("R compact, train 2022-23..2024-25", [f"mix_{v}" for v in ["T", "Td", "RH", "CC"]] + obs, (2022, 2023, 2024)),
                          ("baseline, train 2024-25", [f"mix_{v}" for v in ["T", "Td", "RH", "W", "CC"]], (2024,)),
                          ("baseline, train 2022-23..2024-25", [f"mix_{v}" for v in ["T", "Td", "RH", "W", "CC"]], (2022, 2023, 2024))]:
    data = d.rename(columns={})  # run() drops rows lacking features that start with prev_/hist_; mix_ rows filtered here
    data = data.dropna(subset=[f for f in feats if f.startswith("mix_")])
    p, clim = R.run(feats, train_winters=wins, data=data)
    res[name] = p
    ok = p.notna(); y = d.loc[p.index[ok], "dense"].values
    s = R.all_scores(y, p[ok].values, clim[ok].values)
    print(f"{name:36s} n={s['n']} W POD {s['POD@W']:.2f} FAR {s['FAR@W']:.2f} CSI {s['CSI@W']:.2f} | L POD {s['POD@L']:.2f} FAR {s['FAR@L']:.2f} CSI {s['CSI@L']:.2f} | Brier {s['Brier']:.3f} AUC {s['AUC']:.3f}")
for a, b in [("R compact, train 2024-25", "R compact, train 2022-23..2024-25"), ("baseline, train 2024-25", "baseline, train 2022-23..2024-25")]:
    pa, pb = res[a], res[b]; m = pa.notna() & pb.notna(); idx = pa.index[m]
    y = d.loc[idx, "dense"].values; dates = d.loc[idx, "night"].values
    for lab, t in [("W", R.WATCH), ("L", R.LIKELY)]:
        ci = R.boot_diff(y, pa[idx].values, pb[idx].values, dates, t)
        dc = R.scores(y, (pb[idx].values >= t).astype(int))["CSI"] - R.scores(y, (pa[idx].values >= t).astype(int))["CSI"]
        print(f"{b} vs 1 winter @{lab}: dCSI {dc:+.3f} [{ci['CSI'][0]:+.3f},{ci['CSI'][1]:+.3f}]  dBrier CI [{ci['Brier'][0]:+.4f},{ci['Brier'][1]:+.4f}]")
