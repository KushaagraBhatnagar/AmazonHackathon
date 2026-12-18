"""Baseline rebuild + ablation of accuracy improvements for the Kohra Desk dense-fog model.

Usage:  python3 -I run_experiments.py DATA_DIR [N_BOOT]
Reads DATA_DIR/nights.csv (from build_dataset.py); writes DATA_DIR/results/*.csv|json and prints tables.

Protocols (no test-set leakage; everything is chosen on training data only):
  LOAO  : for each airport A, train on winter 2024-25 at the other 5 airports, test winter 2025-26 at A; pool the 6 test sets.
  TEMP  : train winter 2024-25 at all 6 airports, test 2025-26 at all 6 (no spatial hold-out).
  LOAO+ : like LOAO but training uses winters 2012-13..2024-25 (METAR-only features, which exist for all winters).
Metrics at Watch (p >= 0.28) and Likely (p >= 0.60): POD, FAR, CSI, ETS, frequency bias; plus Brier, BSS (vs training
climatology), ROC AUC and reliability in the brief's bins. CIs: paired bootstrap over test *dates* (all airports on a
resampled date move together, because fog nights are spatially correlated).
"""
import sys, json, pathlib, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.isotonic import IsotonicRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")
DATA = pathlib.Path(sys.argv[1]); NBOOT = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
OUT = DATA / "results"; OUT.mkdir(exist_ok=True)
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN"]
WATCH, LIKELY = 0.28, 0.60
RNG = np.random.default_rng(42)

d = pd.read_csv(DATA / "nights.csv")
d = d[d.airport.isin(AIRPORTS)].reset_index(drop=True)


def fc(model, names, api="prev"):
    return [f"{api}_{model}_{n}" for n in names]


RAW = ["T", "Td", "RH", "W", "CC"]
DER = ["dpd_min", "rh95_h", "w_night", "cool", "cc_night"]
OBS = ["o18_vis_km", "o18_dpd", "o_dpd_trend3h", "o18_wind", "o18_mist"]
PERS = ["prev_dense", "prev_logvis"]
# observed-minus-forecast dew-point depression at 18 IST (same-day humidity bias correction)
for _m in ["bm", "ec", "gfs"]:
    if f"prev_{_m}_dpd18" in d:
        d[f"obsfc_{_m}_dpd18"] = d["o18_dpd"] - d[f"prev_{_m}_dpd18"]

# ---------------------------------------------------------------- metrics

def cont(y, yhat):
    h = int(((y == 1) & (yhat == 1)).sum()); m = int(((y == 1) & (yhat == 0)).sum())
    f = int(((y == 0) & (yhat == 1)).sum()); c = int(((y == 0) & (yhat == 0)).sum())
    return h, m, f, c


def scores(y, yhat):
    h, m, f, c = cont(y, yhat); n = h + m + f + c
    pod = h / (h + m) if h + m else np.nan
    far = f / (h + f) if h + f else np.nan
    csi = h / (h + m + f) if h + m + f else np.nan
    hr = (h + m) * (h + f) / n
    ets = (h - hr) / (h + m + f - hr) if (h + m + f - hr) else np.nan
    bias = (h + f) / (h + m) if h + m else np.nan
    return dict(POD=pod, FAR=far, CSI=csi, ETS=ets, bias=bias)


def all_scores(y, p, clim):
    r = {"n": len(y), "fog": int(y.sum())}
    for name, t in [("W", WATCH), ("L", LIKELY)]:
        for k, v in scores(y, (p >= t).astype(int)).items():
            r[f"{k}@{name}"] = v
    r["Brier"] = np.mean((p - y) ** 2)
    r["BSS"] = 1 - r["Brier"] / np.mean((clim - y) ** 2)
    r["AUC"] = roc_auc_score(y, p)
    return r


def reliability(y, p):
    bins = [0, 0.1, 0.3, 0.5, 0.7, 1.01]; out = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        s = (p >= lo) & (p < hi)
        out.append(f"{lo:.1f}-{min(hi,1):.1f}: n={int(s.sum())} obs={y[s].mean():.2f} pred={p[s].mean():.2f}" if s.sum() else f"{lo:.1f}-{hi:.1f}: n=0")
    return out

# ---------------------------------------------------------------- models

def make_lr(weight=None):
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(C=1.0, max_iter=2000, class_weight=weight))


def make_hgb():
    return make_pipeline(HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                                        l2_regularization=1.0, min_samples_leaf=20, random_state=0))


def oof_by_airport(tr, feats, maker):
    """out-of-fold predictions on the training set, folds = training airports (for calibration)."""
    p = np.full(len(tr), np.nan)
    for a in tr.airport.unique():
        m = tr.airport == a
        if m.sum() == 0 or (~m).sum() == 0 or tr.loc[~m, "dense"].nunique() < 2:
            continue
        mdl = maker().fit(tr.loc[~m, feats], tr.loc[~m, "dense"])
        p[m.values] = mdl.predict_proba(tr.loc[m, feats])[:, 1]
    return p


def fit_predict(tr, te, feats, maker=make_lr, calib=None):
    mdl = maker().fit(tr[feats], tr["dense"])
    p = mdl.predict_proba(te[feats])[:, 1]
    if calib:
        po = oof_by_airport(tr, feats, maker); ok = ~np.isnan(po)
        if calib == "platt":
            z = np.log(np.clip(po[ok], 1e-4, 1 - 1e-4) / (1 - np.clip(po[ok], 1e-4, 1 - 1e-4)))
            c = LogisticRegression(C=1e6).fit(z.reshape(-1, 1), tr["dense"].values[ok])
            zt = np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
            p = c.predict_proba(zt.reshape(-1, 1))[:, 1]
        else:
            c = IsotonicRegression(y_min=0.005, y_max=0.995, out_of_bounds="clip").fit(po[ok], tr["dense"].values[ok])
            p = c.predict(p)
    return p, mdl


def choose_thresholds(y, p):
    """Watch: highest threshold whose OOF POD >= 0.85; Likely: threshold maximising OOF CSI (grid 0.05..0.90)."""
    grid = np.round(np.arange(0.05, 0.91, 0.01), 2)
    pods = np.array([scores(y, (p >= t).astype(int))["POD"] for t in grid])
    csis = np.array([scores(y, (p >= t).astype(int))["CSI"] for t in grid])
    tw = grid[pods >= 0.85].max() if (pods >= 0.85).any() else grid[0]
    return tw, grid[np.nanargmax(csis)]


def run(feats, protocol="LOAO", maker=make_lr, calib=None, train_winters=(2024,), test_winter=2025, data=None, tune=False):
    data = d if data is None else data
    need = [f for f in feats if f.startswith(("prev_", "hist_")) and not f.startswith(("prev_dense", "prev_logvis"))]
    pool = data.dropna(subset=need) if need else data
    te_all = pool[pool.winter == test_winter]
    preds = pd.Series(np.nan, index=te_all.index); clim = pd.Series(np.nan, index=te_all.index)
    thr = pd.DataFrame(np.nan, index=te_all.index, columns=["tW", "tL"])
    splits = [(pool[pool.winter.isin(train_winters)], te_all)] if protocol == "TEMP" else \
             [(pool[pool.winter.isin(train_winters) & (pool.airport != a)], te_all[te_all.airport == a]) for a in AIRPORTS]
    for tr, te in splits:
        if te.empty:
            continue
        p, _ = fit_predict(tr, te, feats, maker, calib); preds[te.index] = p; clim[te.index] = tr.dense.mean()
        if tune:
            po = oof_by_airport(tr, feats, maker); ok = ~np.isnan(po)
            thr.loc[te.index, ["tW", "tL"]] = choose_thresholds(tr["dense"].values[ok], po[ok])
    return (preds, clim, thr) if tune else (preds, clim)


# ---------------------------------------------------------------- bootstrap

def boot_diff(y, p_a, p_b, dates, t, nboot=NBOOT):
    """paired bootstrap over dates of metric(b) - metric(a) at threshold t, and Brier diff."""
    ud = np.unique(dates); idx = {u: np.where(dates == u)[0] for u in ud}
    res = {k: [] for k in ["POD", "FAR", "CSI", "Brier"]}
    for _ in range(nboot):
        s = np.concatenate([idx[u] for u in RNG.choice(ud, len(ud), replace=True)])
        a = scores(y[s], (p_a[s] >= t).astype(int)); b = scores(y[s], (p_b[s] >= t).astype(int))
        for k in ["POD", "FAR", "CSI"]:
            res[k].append(b[k] - a[k])
        res["Brier"].append(np.mean((p_b[s] - y[s]) ** 2) - np.mean((p_a[s] - y[s]) ** 2))
    return {k: (np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5)) for k, v in res.items()}


def boot_ci(y, p, dates, t, nboot=NBOOT):
    ud = np.unique(dates); idx = {u: np.where(dates == u)[0] for u in ud}
    res = {k: [] for k in ["POD", "FAR", "CSI"]}
    for _ in range(nboot):
        s = np.concatenate([idx[u] for u in RNG.choice(ud, len(ud), replace=True)])
        r = scores(y[s], (p[s] >= t).astype(int))
        for k in res:
            res[k].append(r[k])
    return {k: (np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5)) for k, v in res.items()}


# ---------------------------------------------------------------- experiments
EXPS = {}
def add(name, feats, **kw):
    EXPS[name] = (feats, kw)

BM, EC, GFS = "bm", "ec", "gfs"
REC = "R compact: bm T,Td,RH,CC + o18 dpd,wind,trend,vis + last-night logvis"
# 0. baseline variants (what the team probably had)
add("B0 baseline: best_match raw night means (5 vars), LR", fc(BM, RAW))
add("B0w baseline + class_weight=balanced", fc(BM, RAW), maker=lambda: make_lr("balanced"))
add("B0 TEMP (no airport hold-out)", fc(BM, RAW), protocol="TEMP")
# 1. evening observations + persistence
add("+1 evening obs (18 IST METAR)", fc(BM, RAW) + OBS)
add("+1b persistence only (last night)", fc(BM, RAW) + PERS)
add("+1c evening obs + persistence", fc(BM, RAW) + OBS + PERS)
add("R compact: bm T,Td,RH,CC + o18 dpd,wind,trend,vis + last-night logvis", fc(BM, ["T", "Td", "RH", "CC"]) + ["o18_dpd", "o18_wind", "o_dpd_trend3h", "o18_vis_km", "prev_logvis"])
add("+1d evening obs + pers + obs-minus-fcst spread", fc(BM, RAW) + OBS + PERS + ["obsfc_bm_dpd18"])
add("+1c with C=0.1 (stronger L2)", fc(BM, RAW) + OBS + PERS, maker=lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)))
add("+1c TEMP (no airport hold-out)", fc(BM, RAW) + OBS + PERS, protocol="TEMP")
add("+1c + Platt", fc(BM, RAW) + OBS + PERS, calib="platt")
add("obs+persistence only (no forecast)", OBS + PERS)
add("persistence-only LR", PERS)
# 2. derived radiation-fog features
add("+2 derived fcst features", fc(BM, RAW + DER))
add("2' derived only (bm)", fc(BM, DER))
# 3. model choice
add("3a ECMWF raw", fc(EC, RAW))
add("3b GFS raw", fc(GFS, RAW))
add("3c ECMWF raw+derived", fc(EC, RAW + DER))
add("3d ECMWF+bm derived (2-model)", fc(EC, DER) + fc(BM, DER))
# 4. calibration
add("+4 baseline + Platt (OOF)", fc(BM, RAW), calib="platt")
add("4b baseline + isotonic (OOF)", fc(BM, RAW), calib="iso")
# combined
add("C1 bm raw+derived + obs + pers", fc(BM, RAW + DER) + OBS + PERS)
add("C2 ec raw+derived + obs + pers", fc(EC, RAW + DER) + OBS + PERS)
add("C3 bm derived + obs + pers (compact)", fc(BM, DER) + OBS + PERS)
add("C1 + Platt", fc(BM, RAW + DER) + OBS + PERS, calib="platt")
add("C3 + Platt", fc(BM, DER) + OBS + PERS, calib="platt")
add("C3 + isotonic", fc(BM, DER) + OBS + PERS, calib="iso")
# 6. gradient boosting check
add("6 HGB on C1 features", fc(BM, RAW + DER) + OBS + PERS, maker=make_hgb)
add("6b HGB on C1 + Platt", fc(BM, RAW + DER) + OBS + PERS, maker=make_hgb, calib="platt")
# 5. more winters (METAR-only features available for 2012-2024)
add("5a obs+pers, train 2024-25 only", OBS + PERS)
add("5b obs+pers, train 2012-13..2024-25", OBS + PERS, train_winters=tuple(range(2012, 2025)))
add("5c obs+pers, train 2012..2024 + Platt", OBS + PERS, train_winters=tuple(range(2012, 2025)), calib="platt")


def main():
    rows, preds = [], {}
    for name, (feats, kw) in EXPS.items():
        p, clim = run(feats, **kw)
        ok = p.notna()
        y = d.loc[p.index[ok], "dense"].values
        r = {"exp": name, "protocol": kw.get("protocol", "LOAO"), **all_scores(y, p[ok].values, clim[ok].values)}
        rows.append(r); preds[name] = p
        print(f"{name:45s} n={r['n']} fog={r['fog']} W: POD {r['POD@W']:.2f} FAR {r['FAR@W']:.2f} CSI {r['CSI@W']:.2f} "
              f"| L: POD {r['POD@L']:.2f} FAR {r['FAR@L']:.2f} CSI {r['CSI@L']:.2f} | Brier {r['Brier']:.3f} BSS {r['BSS']:+.2f} AUC {r['AUC']:.3f}", flush=True)
    res = pd.DataFrame(rows); res.to_csv(OUT / "ablation.csv", index=False)
    P = pd.DataFrame(preds); P = pd.concat([d.loc[P.index, ["airport", "night", "winter", "dense", "min_vis"]], P], axis=1)
    P.to_csv(OUT / "test_predictions.csv", index=False)

    # common test set for paired comparisons: nights where all forecast-based models have predictions
    base = "B0 baseline: best_match raw night means (5 vars), LR"
    print("\nPaired bootstrap vs baseline (same nights), 95% CI of difference; ", NBOOT, "resamples over dates")
    ci_rows = []
    for name in EXPS:
        if name == base or EXPS[name][1].get("protocol") == "TEMP":
            continue
        m = P[base].notna() & P[name].notna()
        y = P.loc[m, "dense"].values; a = P.loc[m, base].values; b = P.loc[m, name].values; dates = P.loc[m, "night"].values
        for tname, t in [("W", WATCH), ("L", LIKELY)]:
            ci = boot_diff(y, a, b, dates, t)
            sa, sb = scores(y, (a >= t).astype(int)), scores(y, (b >= t).astype(int))
            ci_rows.append(dict(exp=name, thr=tname, n=int(m.sum()),
                                dPOD=sb["POD"] - sa["POD"], dPOD_lo=ci["POD"][0], dPOD_hi=ci["POD"][1],
                                dFAR=sb["FAR"] - sa["FAR"], dFAR_lo=ci["FAR"][0], dFAR_hi=ci["FAR"][1],
                                dCSI=sb["CSI"] - sa["CSI"], dCSI_lo=ci["CSI"][0], dCSI_hi=ci["CSI"][1],
                                dBrier=np.mean((b - y) ** 2) - np.mean((a - y) ** 2), dBrier_lo=ci["Brier"][0], dBrier_hi=ci["Brier"][1]))
    C = pd.DataFrame(ci_rows); C.to_csv(OUT / "bootstrap_vs_baseline.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(C.round(3).to_string(index=False))

    # absolute CIs + reliability + per-airport for baseline and chosen best
    extra = {}
    for name in [base, "B0w baseline + class_weight=balanced", "+1c evening obs + persistence", "C3 + Platt", "C1 bm raw+derived + obs + pers", "C3 bm derived + obs + pers (compact)", "C1 + Platt"]:
        m = P[name].notna(); y = P.loc[m, "dense"].values; p = P.loc[m, name].values
        extra[name] = {"ci_watch": boot_ci(y, p, P.loc[m, "night"].values, WATCH),
                       "ci_likely": boot_ci(y, p, P.loc[m, "night"].values, LIKELY),
                       "reliability": reliability(y, p),
                       "per_airport_watch": {a: scores(P.loc[m & (P.airport == a), "dense"].values,
                                                       (P.loc[m & (P.airport == a), name].values >= WATCH).astype(int))
                                             for a in AIRPORTS}}
        print("\n", name); print(json.dumps(extra[name], indent=1, default=lambda x: round(float(x), 3)))
    # thresholds chosen on training out-of-fold predictions (uncalibrated LR), test on 2025-26
    print("\nTuned thresholds (chosen on training OOF only: Watch = POD>=0.85, Likely = max CSI)")
    trows = []
    for name in [base, "+1c evening obs + persistence", "C1 bm raw+derived + obs + pers", "5b obs+pers, train 2012-13..2024-25"]:
        feats, kw = EXPS[name]
        p, clim, thr = run(feats, tune=True, **kw)
        ok = p.notna(); y = d.loc[p.index[ok], "dense"].values; pv = p[ok].values
        for lab, col in [("Watch", "tW"), ("Likely", "tL")]:
            t = thr.loc[ok, col].values
            r = scores(y, (pv >= t).astype(int))
            trows.append(dict(exp=name, level=lab, thr_mean=float(np.mean(t)), thr_min=float(np.min(t)), thr_max=float(np.max(t)), **r))
            P[f"{name}|{col}"] = np.nan; P.loc[p.index[ok], f"{name}|{col}"] = t
    T = pd.DataFrame(trows); T.to_csv(OUT / "tuned_thresholds.csv", index=False); print(T.round(3).to_string(index=False))
    m = P[base].notna() & P["+1c evening obs + persistence"].notna()
    for col in ["tW", "tL"]:
        y = P.loc[m, "dense"].values; dates = P.loc[m, "night"].values
        ya = (P.loc[m, base].values >= P.loc[m, f"{base}|{col}"].values)
        yb = (P.loc[m, "+1c evening obs + persistence"].values >= P.loc[m, f"+1c evening obs + persistence|{col}"].values)
        ud = np.unique(dates); idx = {u: np.where(dates == u)[0] for u in ud}; dc = []
        for _ in range(NBOOT):
            s_ = np.concatenate([idx[u] for u in RNG.choice(ud, len(ud), replace=True)])
            dc.append(scores(y[s_], yb[s_].astype(int))["CSI"] - scores(y[s_], ya[s_].astype(int))["CSI"])
        print(f"tuned {col}: dCSI (+1c minus baseline) = {scores(y, yb.astype(int))['CSI'] - scores(y, ya.astype(int))['CSI']:+.3f}, 95% CI [{np.percentile(dc, 2.5):+.3f}, {np.percentile(dc, 97.5):+.3f}]")
    P.to_csv(OUT / "test_predictions.csv", index=False)
    (OUT / "extra.json").write_text(json.dumps(extra, indent=1, default=lambda x: round(float(x), 4)))


if __name__ == "__main__":
    main()
