"""Write the final production models to app/models/ (CONTRACT section 5).

Usage:  python3 -I final_models.py DATA_DIR
For each run (18:00, 22:00, 00:00) it takes the candidate adopted in DATA_DIR/results/round3/decisions.csv (if
several pass, the one with the largest Brier gain), otherwise the Round 2 reference. Trained on winters 2024-25 +
2025-26, all 6 training airports (the 2026-27 holdout nights are NOT added to the fit). Version "v3-<run>" if the
feature set changed, else "v2-<run>" (the coefficients of an unchanged model are identical to Round 2, checked).
Metrics: out-of-sample Round 3 figures (pooled two-way LOAO, stationary block bootstrap CIs) and the live holdout.
"""
import sys, json, pathlib
import numpy as np, pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.argv = [sys.argv[0], sys.argv[1], "0"]          # run_round3 reads DATA_DIR from argv; no bootstrap here
import run_round3 as R  # noqa: E402
from evalkit import make_lr, WATCH, LIKELY  # noqa: E402
from labels import write_model  # noqa: E402

DATA = pathlib.Path(sys.argv[1]); RES = DATA / "results" / "round3"
APP = HERE.parents[2] / "app" / "models"; R2 = HERE.parent / "round2"
dec = pd.read_csv(RES / "decisions.csv"); pair = pd.read_csv(RES / "paired_vs_reference.csv")
head = pd.read_csv(RES / "headline.csv"); ho = pd.read_csv(RES / "holdout_2026_27.csv")
EXP = {e[0]: e for e in R.EXPS}
TARGET_TXT = {"dense00": "any METAR vis <= 200 m, 00:00-10:00 IST on D",
              "dense01": "any METAR vis <= 200 m, 01:00-10:00 IST on D"}
ISSUE_TXT = {"1800": "18:00 on D-1", "2200": "22:00 on D-1", "0000": "00:00 on D"}
VARIANT_TXT = {"REF18": "18:00 R compact (round-1 reference)", "REF22": "22:00 update: R + 22:00 METAR",
               "REF00": "00:00 update: R + 22:00 + 00:00 METAR (night trajectory)"}

summary = {}
for run in ("1800", "2200", "0000"):
    ok = dec[(dec.run.astype(str).str.zfill(4) == run) & dec.adopt]
    key = R.REF[run]
    if len(ok):
        cand = pair[pair.exp.isin(ok.exp)].sort_values("dBrier")
        key = cand.exp.iloc[0]
    _, _, target, feats, C = EXP[key]
    tr = R.arch.dropna(subset=[target])
    c = R.choose_C(tr, feats, target) if C == "nested" else C
    mdl = make_lr(c).fit(tr[feats], tr[target])
    imp, sc, lr = mdl.steps[0][1], mdl.steps[1][1], mdl.steps[2][1]
    changed = key != R.REF[run]
    base = {"model": "logistic_regression", "variant": VARIANT_TXT.get(key, key), "issue_time_ist": ISSUE_TXT[run],
            "target": TARGET_TXT[target],
            "trained_on": "winters 2024-25 + 2025-26 (15 Nov-15 Feb), VIDP VILK VIAR VIJP VEPT VEBN",
            "n_train": int(len(tr)), "n_fog": int(tr[target].sum()), "features": feats,
            "impute_median": [round(float(x), 5) for x in imp.statistics_],
            "mean": [round(float(x), 5) for x in sc.mean_], "scale": [round(float(x), 5) for x in sc.scale_],
            "coef_standardised": [round(float(x), 5) for x in lr.coef_[0]],
            "intercept": round(float(lr.intercept_[0]), 5), "l2_C": c,
            "thresholds": {"watch": WATCH, "likely": LIKELY},
            "how_to_score": "x=(value or impute_median); z=(x-mean)/scale; p=1/(1+exp(-(intercept+sum(coef*z))))"}
    if not changed:
        old = json.loads((R2 / f"model_{run}.json").read_text())
        same = old["features"] == feats and np.allclose(old["coef_standardised"], base["coef_standardised"], atol=2e-5) \
            and abs(old["intercept"] - base["intercept"]) < 2e-5
        print(run, "unchanged reference; coefficients identical to round 2:", same)
    h = head[head.exp == key].iloc[0]
    m = {"source": "round 3, pooled two-way leave-one-airport-out on winters 2024-25 and 2025-26 (out-of-sample); "
                   "CIs from a stationary block bootstrap over dates (mean block 5 days, 2000 draws)",
         "n": int(h.n), "fog": int(h.events)}
    for k in ["POD@Watch", "FAR@Watch", "CSI@Watch", "POD@Likely", "FAR@Likely", "CSI@Likely", "Brier",
              "cal_intercept", "cal_slope", "REV@Watch", "REV@Likely"]:
        m[k] = round(float(h[k]), 3); m[k + "_ci95"] = [round(float(h[k + "_lo"]), 3), round(float(h[k + "_hi"]), 3)]
    m["AUC"] = round(float(h.AUC), 3)
    m["REV_note"] = "REV@Watch for a user with cost/loss 0.28, REV@Likely for cost/loss 0.60"
    hh = ho[(ho.exp == key) & (ho.group == "holdout_train_airports")]
    if len(hh):
        x = hh.iloc[0]
        m["live_holdout_2026_27"] = {
            "period": "nights 15 Nov - 19 Dec 2026 at the training airports that have a holdout forecast (" + ",".join(sorted(R.hold[R.hold.airport.isin(R.AIRPORTS)].airport.unique())) + "), not used in training",
            "n": int(x.n), "fog": int(x.events),
            "hits@Watch": int(x["hits@Watch"]), "misses@Watch": int(x["misses@Watch"]), "false_alarms@Watch": int(x["fa@Watch"]),
            "hits@Likely": int(x["hits@Likely"]), "false_alarms@Likely": int(x["fa@Likely"]),
            "Brier": round(float(x.Brier), 3), "AUC": None if pd.isna(x.AUC) else round(float(x.AUC), 3)}
    extra = {}
    if any(f.startswith("ukmo_") for f in feats):
        extra["forecast_requirements"] = [
            {"model": "best_match", "variables": ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "cloud_cover"]},
            {"model": "ukmo_seamless", "variables": ["visibility"], "as": "visibility"}]
    obs_needs = sorted({"pressure_hpa" for f in feats if f in ("o18_p", "o_p_trend3h")} |
                       {"wind_dir_deg" for f in feats if "wdir" in f})
    if obs_needs:
        extra["observation_requirements"] = obs_needs
    ver = f"{'v3' if changed else 'v2'}-{run}"
    write_model(APP / f"model_{run}.json", base, ver, m, extra)
    summary[run] = {"version": ver, "variant": key, "features": feats}
    print("wrote", run, ver, key)
(RES / "final_models.json").write_text(json.dumps(summary, indent=1))
