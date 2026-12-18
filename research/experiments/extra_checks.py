"""Robustness checks and replay nights.

Usage:  python3 -I extra_checks.py DATA_DIR [N_BOOT]
  1. Reverse direction: train winter 2025-26, test 2024-25 (LOAO), baseline vs +evening obs + persistence.
  2. More winters for the METAR-only model: paired bootstrap 13 winters vs 1 winter.
  3. Replay nights at Delhi (16 Dec 2025, 30 Dec 2025, 4 Jan 2026) from the LOAO test predictions.
  4. Agra (VIAG) sanity check: how often Agra dense fog coincides with Delhi dense fog (nights with >= 3 Agra reports).
  5. Coefficients of the recommended model trained on all 6 airports, winter 2024-25 + 2025-26, exported as JSON.
"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import run_experiments as R

DATA = R.DATA
B = "B0 baseline: best_match raw night means (5 vars), LR"
BEST = "+1c evening obs + persistence"


def paired(name_a, pa, name_b, pb):
    m = pa.notna() & pb.notna()
    y = R.d.loc[m[m].index, "dense"].values; a = pa[m].values; b = pb[m].values
    dates = R.d.loc[m[m].index, "night"].values
    for lab, t in [("Watch", R.WATCH), ("Likely", R.LIKELY)]:
        sa, sb = R.scores(y, (a >= t).astype(int)), R.scores(y, (b >= t).astype(int))
        ci = R.boot_diff(y, a, b, dates, t)
        print(f"  {lab}: {name_a}: POD {sa['POD']:.2f} FAR {sa['FAR']:.2f} CSI {sa['CSI']:.2f} | {name_b}: POD {sb['POD']:.2f} "
              f"FAR {sb['FAR']:.2f} CSI {sb['CSI']:.2f} | dCSI {sb['CSI']-sa['CSI']:+.3f} [{ci['CSI'][0]:+.3f},{ci['CSI'][1]:+.3f}] "
              f"dFAR {sb['FAR']-sa['FAR']:+.3f} [{ci['FAR'][0]:+.3f},{ci['FAR'][1]:+.3f}]")
    print(f"  Brier {np.mean((a-y)**2):.3f} -> {np.mean((b-y)**2):.3f}; n={len(y)} fog={int(y.sum())}")


def main():
    out = {}
    print("1. Reverse direction (train 2025-26, test 2024-25, LOAO)")
    pa, _ = R.run(R.EXPS[B][0], train_winters=(2025,), test_winter=2024)
    pb, _ = R.run(R.EXPS[BEST][0], train_winters=(2025,), test_winter=2024)
    paired("baseline", pa, "+obs+pers", pb)

    print("\n1b. Two-way pooled test: (train 24-25 -> test 25-26) + (train 25-26 -> test 24-25), LOAO, paired vs baseline")
    names = [B, "+1 evening obs (18 IST METAR)", "+1b persistence only (last night)", BEST, R.REC, "+2 derived fcst features",
             "3a ECMWF raw", "3b GFS raw", "3d ECMWF+bm derived (2-model)", "+4 baseline + Platt (OOF)", "C1 bm raw+derived + obs + pers",
             "6 HGB on C1 features", "obs+persistence only (no forecast)"]
    two = {}
    for n in names:
        feats, kw = R.EXPS[n]
        kw = {k: v for k, v in kw.items() if k not in ("train_winters",)}
        p1, _ = R.run(feats, train_winters=(2024,), test_winter=2025, **kw)
        p2, _ = R.run(feats, train_winters=(2025,), test_winter=2024, **kw)
        two[n] = pd.concat([p1, p2])
    rows = []
    for n in names:
        m = two[B].notna() & two[n].reindex(two[B].index).notna()
        idx = two[B].index[m]
        y = R.d.loc[idx, "dense"].values; a = two[B][idx].values; b = two[n][idx].values
        dates = R.d.loc[idx, "night"].values
        for lab, t in [("Watch", R.WATCH), ("Likely", R.LIKELY)]:
            sb = R.scores(y, (b >= t).astype(int)); sa = R.scores(y, (a >= t).astype(int))
            ci = R.boot_diff(y, a, b, dates, t) if n != B else {k: (0, 0) for k in ["POD", "FAR", "CSI", "Brier"]}
            rows.append(dict(exp=n, level=lab, n=len(y), fog=int(y.sum()), POD=sb["POD"], FAR=sb["FAR"], CSI=sb["CSI"], ETS=sb["ETS"],
                             Brier=np.mean((b - y) ** 2), AUC=R.roc_auc_score(y, b),
                             dCSI=sb["CSI"] - sa["CSI"], dCSI_lo=ci["CSI"][0], dCSI_hi=ci["CSI"][1],
                             dFAR=sb["FAR"] - sa["FAR"], dFAR_lo=ci["FAR"][0], dFAR_hi=ci["FAR"][1],
                             dPOD=sb["POD"] - sa["POD"], dPOD_lo=ci["POD"][0], dPOD_hi=ci["POD"][1],
                             dBrier=np.mean((b - y) ** 2) - np.mean((a - y) ** 2), dBrier_lo=ci["Brier"][0], dBrier_hi=ci["Brier"][1]))
    T = pd.DataFrame(rows); T.to_csv(DATA / "results" / "twoway_pooled.csv", index=False)
    with pd.option_context("display.width", 300, "display.max_columns", 30):
        print(T.round(3).to_string(index=False))
    pd.DataFrame(two).assign(airport=R.d.airport, night=R.d.night, dense=R.d.dense).dropna(subset=[B]).to_csv(DATA / "results" / "twoway_predictions.csv")

    print("\n2. METAR-only model: 13 training winters vs 1 (test 2025-26, LOAO)")
    pa, _ = R.run(R.OBS + R.PERS, train_winters=(2024,))
    pb, _ = R.run(R.OBS + R.PERS, train_winters=tuple(range(2012, 2025)))
    paired("1 winter", pa, "13 winters", pb)

    print("\n3. Replay nights at Delhi (VIDP), LOAO test predictions (Delhi held out of training)")
    P = pd.read_csv(DATA / "results" / "test_predictions.csv")
    cols = [B, BEST, R.REC, "C1 bm raw+derived + obs + pers", "3a ECMWF raw"]
    r = P[(P.airport == "VIDP") & P.night.isin(["2025-12-16", "2025-12-30", "2026-01-04"])][["night", "dense", "min_vis"] + cols]
    feats = R.d[(R.d.airport == "VIDP") & R.d.night.isin(r.night)][["night", "o18_vis_km", "o18_dpd", "o_dpd_trend3h", "o18_wind", "o18_mist", "prev_dense", "prev_bm_RH", "prev_bm_W", "prev_bm_dpd_min"]]
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        print(r.round(2).to_string(index=False)); print(feats.round(2).to_string(index=False))
    out["replay"] = r.round(3).to_dict(orient="records")

    print("\n4. Agra (VIAG) vs Delhi (VIDP): nights with >= 3 Agra reports 00-10 IST")
    ag = pd.read_csv(DATA / "iem" / "VIAG.csv", na_values=["M", "T"], keep_default_na=False)
    ag["ist"] = pd.to_datetime(ag.valid) + pd.Timedelta(hours=5, minutes=30)
    ag = ag[(ag.ist.dt.hour < 10) & ag.vsby.notna()]
    ag["night"] = ag.ist.dt.date.astype(str)
    g = ag.groupby("night").agg(n=("vsby", "size"), minv=("vsby", "min"))
    g = g[(g.n >= 3)]
    g["ag_dense"] = (g.minv * 1609.344 <= 202).astype(int)
    dp = R.d[R.d.airport == "VIDP"].set_index("night")["dense"]
    j = g.join(dp.rename("vidp_dense"), how="inner")
    j["month"] = pd.to_datetime(j.index).month
    j = j[j.month.isin([11, 12, 1, 2])]
    ct = pd.crosstab(j.ag_dense, j.vidp_dense)
    print(f"  nights {len(j)}; Agra dense {int(j.ag_dense.sum())}; Delhi dense {int(j.vidp_dense.sum())}"); print(ct.to_string())
    out["agra_vs_delhi"] = {"nights": len(j), "crosstab": ct.to_dict()}
    live = g[g.index >= "2026-11-15"]
    print(f"  current winter 2026-27 (15 Nov - 18 Dec): Agra nights {len(live)}, dense {int(live.ag_dense.sum())}, "
          f"min vis by night (m): {dict((k, int(v*1609.344)) for k, v in live.minv.items() if v*1609.344 < 1000)}")

    print("\n5. Recommended model trained on 2024-25 + 2025-26, all 6 airports -> JSON coefficients")
    feats = R.EXPS[R.REC][0]
    tr = R.d[R.d.winter.isin([2024, 2025])].dropna(subset=[f for f in feats if f.startswith("prev_bm")])
    mdl = R.make_lr().fit(tr[feats], tr["dense"])
    oof = R.oof_by_airport(tr, feats, R.make_lr)   # leave-one-airport-out over both winters, for threshold choice
    imp, sc, lr = mdl.steps[0][1], mdl.steps[1][1], mdl.steps[2][1]
    model = {"model": "logistic_regression", "target": "dense fog (any METAR vis <= 200 m, 00-10 IST)",
             "issue_time": "18:00 IST on the evening before",
             "trained_on": "winters 2024-25 and 2025-26 (15 Nov-15 Feb), VIDP VILK VIAR VIJP VEPT VEBN",
             "n_train": int(len(tr)), "n_fog": int(tr.dense.sum()),
             "features": feats, "impute_median": list(np.round(imp.statistics_, 5)),
             "mean": list(np.round(sc.mean_, 5)), "scale": list(np.round(sc.scale_, 5)),
             "coef_standardised": list(np.round(lr.coef_[0], 5)), "intercept": round(float(lr.intercept_[0]), 5),
             "thresholds_brief": {"watch": R.WATCH, "likely": R.LIKELY},
             "thresholds_tuned_oof": dict(zip(["watch_pod85", "likely_maxcsi"], [float(x) for x in R.choose_thresholds(tr["dense"].values[~np.isnan(oof)], oof[~np.isnan(oof)])])),
             "how_to_score": "x=(value or impute_median); z=(x-mean)/scale; p=1/(1+exp(-(intercept+sum(coef*z))))"}
    for f, c in sorted(zip(feats, lr.coef_[0]), key=lambda t: -abs(t[1])):
        print(f"  {f:22s} {c:+.3f}")
    print("  thresholds chosen on LOAO out-of-fold (both winters):", model["thresholds_tuned_oof"])
    for lab, t in model["thresholds_tuned_oof"].items():
        print(f"   OOF at {lab}={t}: ", {k: round(v, 3) for k, v in R.scores(tr["dense"].values, (oof >= t).astype(int)).items()})
    (DATA.parent / "model_recommended.json").write_text(json.dumps(model, indent=1))
    print("\n6. Historical-Forecast (stitched short-lead) vs Previous-Runs day-ahead at Delhi (only VIDP fetched; 429 after)")
    v = R.d[R.d.airport == "VIDP"]
    for m in ["bm", "ec", "gfs"]:
        have = v[f"hist_{m}_RH"].notna() if f"hist_{m}_RH" in v else pd.Series(False, index=v.index)
        print(f"  hist {m}: nights with data per winter {v[have].groupby('winter').size().to_dict()}")
    both = v.dropna(subset=["prev_bm_RH", "hist_bm_RH"])
    for f in ["RH", "dpd_min", "W"]:
        for m in ["bm", "ec", "gfs"]:
            a, b = f"prev_{m}_{f}", f"hist_{m}_{f}"
            if b not in both or both[b].isna().all():
                continue
            bb = both.dropna(subset=[a, b])
            sgn = -1 if f in ("dpd_min", "W") else 1
            print(f"  {f:8s} {m:4s} n={len(bb)} mean prev {bb[a].mean():6.2f} hist {bb[b].mean():6.2f} r={np.corrcoef(bb[a], bb[b])[0,1]:.2f} "
                  f"AUC(single feature) prev {R.roc_auc_score(bb.dense, sgn*bb[a]):.3f} hist {R.roc_auc_score(bb.dense, sgn*bb[b]):.3f}")
    (DATA / "results" / "extra_checks.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
