"""Copy the Round 2 production models into app/models/ with the CONTRACT section-5 fields (version, created,
metrics from the Round 2 evaluation, feature labels). Usage: python3 -I export_v2.py"""
import csv, json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from labels import write_model

R2 = HERE.parent / "round2"; RES = HERE.parent / "data" / "results" / "round2" / "headline.csv"
OUT = HERE.parents[2] / "app" / "models"; OUT.mkdir(exist_ok=True)
rows = {r["exp"]: r for r in csv.DictReader(open(RES))}
for run in ("1800", "2200", "0000"):
    base = json.loads((R2 / f"model_{run}.json").read_text())
    r = rows[base["variant"]]
    m = {"source": "round 2, pooled two-way leave-one-airport-out (out-of-sample)", "n": int(r["n"]), "fog": int(r["fog"])}
    for k in ["POD@Watch", "FAR@Watch", "CSI@Watch", "POD@Likely", "FAR@Likely", "CSI@Likely", "Brier"]:
        m[k] = round(float(r[k]), 3); m[k + "_ci95"] = [round(float(r[k + "_lo"]), 3), round(float(r[k + "_hi"]), 3)]
    m["AUC"] = round(float(r["AUC"]), 3)
    write_model(OUT / f"model_{run}.json", base, f"v2-{run}", m)
    print("wrote", run)
