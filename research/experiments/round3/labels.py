"""Display labels (English, Hindi, unit) for every feature a model file may use, and a helper that writes a
model JSON in the CONTRACT section-5 schema."""
import datetime as dt
import json

LABELS = {
    "prev_bm_T": ("Forecast night temperature", "रात का पूर्वानुमानित तापमान", "°C"),
    "prev_bm_Td": ("Forecast night dew point", "रात का पूर्वानुमानित ओसांक", "°C"),
    "prev_bm_RH": ("Forecast night humidity", "रात की पूर्वानुमानित नमी", "%"),
    "prev_bm_CC": ("Forecast night cloud cover", "रात का पूर्वानुमानित बादल", "%"),
    "prev_bm_CCL": ("Forecast night low cloud", "रात के निचले बादल (पूर्वानुमान)", "%"),
    "o18_dpd": ("6 pm humidity gap (T−Td)", "शाम 6 बजे नमी का अंतर (T−Td)", "°C"),
    "o18_wind": ("Wind at 6 pm", "शाम 6 बजे हवा", "kt"),
    "o_dpd_trend3h": ("Humidity gap change 3–6 pm", "दोपहर 3 से शाम 6 तक नमी के अंतर में बदलाव", "°C"),
    "o18_vis_km": ("Visibility at 6 pm", "शाम 6 बजे दृश्यता", "km"),
    "o18_logvis": ("Visibility at 6 pm", "शाम 6 बजे दृश्यता", "log10 m"),
    "o18_hz": ("Haze or smoke at 6 pm", "शाम 6 बजे धुंध या धुआँ", "yes/no"),
    "o18_p": ("Pressure at 6 pm", "शाम 6 बजे वायुदाब", "hPa"),
    "o_p_trend3h": ("Pressure change 3–6 pm", "दोपहर 3 से शाम 6 तक वायुदाब में बदलाव", "hPa"),
    "o18_wdir_sin": ("Wind direction at 6 pm (east–west part)", "शाम 6 बजे हवा की दिशा (पूर्व–पश्चिम)", "sin"),
    "o18_wdir_cos": ("Wind direction at 6 pm (north–south part)", "शाम 6 बजे हवा की दिशा (उत्तर–दक्षिण)", "cos"),
    "prev_logvis": ("Lowest visibility last night", "पिछली रात न्यूनतम दृश्यता", "log10 m"),
    "doy_sin": ("Time of winter (seasonal cycle)", "सर्दी का समय (मौसमी चक्र)", "sin"),
    "doy_cos": ("Time of winter (seasonal cycle)", "सर्दी का समय (मौसमी चक्र)", "cos"),
    "soil_m01": ("Forecast topsoil moisture", "पूर्वानुमानित ऊपरी मिट्टी नमी", "m³/m³"),
    "ukmo_vis_night_minlog": ("UK Met Office forecast night visibility", "यूके मौसम कार्यालय की रात दृश्यता", "log10 m"),
    "d2200_0000_logvis": ("Visibility change 10 pm → midnight", "रात 10 से 12 बजे तक दृश्यता में बदलाव", "log10 m"),
    "d2200_0000_dpd": ("Humidity gap change 10 pm → midnight", "रात 10 से 12 बजे तक नमी के अंतर में बदलाव", "°C"),
    "d2200_0000_cool": ("Cooling 10 pm → midnight", "रात 10 से 12 बजे तक ठंडक", "°C"),
}
for tag, en, hi in (("o22", "10 pm", "रात 10 बजे"), ("o00", "midnight", "रात 12 बजे")):
    LABELS.update({
        f"{tag}_logvis": (f"Visibility at {en}", f"{hi} दृश्यता", "log10 m"),
        f"{tag}_dpd": (f"Humidity gap at {en} (T−Td)", f"{hi} नमी का अंतर (T−Td)", "°C"),
        f"{tag}_dpd_tr": (f"Humidity gap change 6 pm → {en}", f"शाम 6 से {hi} तक नमी के अंतर में बदलाव", "°C"),
        f"{tag}_wind": (f"Wind at {en}", f"{hi} हवा", "kt"),
        f"{tag}_br": (f"Mist reported at {en}", f"{hi} कुहासा दर्ज", "yes/no"),
        f"{tag}_fg": (f"Fog reported at {en}", f"{hi} कोहरा दर्ज", "yes/no"),
        f"{tag}_cool": (f"Cooling 6 pm → {en}", f"शाम 6 से {hi} तक ठंडक", "°C"),
        f"{tag}_minlogvis": (f"Lowest visibility 6 pm → {en}", f"शाम 6 से {hi} तक न्यूनतम दृश्यता", "log10 m"),
        f"{tag}_p": (f"Pressure at {en}", f"{hi} वायुदाब", "hPa"),
    })


def feature_labels(features):
    out = {}
    for f in features:
        en, hi, unit = LABELS[f]
        out[f] = {"en": en, "hi": hi, "unit": unit}
    return out


def write_model(path, base, version, metrics, extra=None):
    """base: dict in the round-2 model schema. Adds version, created, metrics, feature_labels."""
    js = dict(base)
    js["version"] = version
    js["created"] = dt.date.today().isoformat()
    js["feature_labels"] = feature_labels(js["features"])
    js["metrics"] = metrics
    js.update(extra or {})
    order = ["model", "version", "variant", "issue_time_ist", "target", "trained_on", "n_train", "n_fog", "features",
             "feature_labels", "impute_median", "mean", "scale", "coef_standardised", "intercept", "thresholds",
             "forecast_requirements", "metrics", "how_to_score", "created"]
    js = {k: js[k] for k in order if k in js} | {k: v for k, v in js.items() if k not in order}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(js, fh, indent=1, ensure_ascii=False)
    return js
