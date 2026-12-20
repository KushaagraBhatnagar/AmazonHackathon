// Small helpers: HTML escaping, IST time formatting, element creation.

export function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const IST_TIME = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false,
});
const IST_DATETIME = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false,
});

/** "23:41 IST" from a UTC ISO string. */
export function istTime(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "–" : `${IST_TIME.format(d)} IST`;
}

/** "19 Dec, 23:41 IST" from a UTC ISO string. */
export function istDateTime(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "–" : `${IST_DATETIME.format(d)} IST`;
}

/** "Fri 19 Dec 2026" from "2026-12-19" (a calendar date, no time zone shift). */
export function nightLabel(night, lang = "en") {
  if (!night) return "–";
  const [y, m, d] = night.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d, 12));
  return new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : "en-GB", {
    timeZone: "UTC", weekday: "short", day: "numeric", month: "short", year: "numeric",
  }).format(dt);
}

/** Today's date in IST as YYYY-MM-DD. */
export function todayIst() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
}

/** A model probability as a percentage. It is never shown as 0% or 100%: the model is not that certain. */
export function fmtP(p) {
  if (typeof p !== "number") return "–";
  if (p >= 0.995) return ">99%";
  if (p < 0.005) return "<1%";
  return `${Math.round(p * 100)}%`;
}

export function fmtNum(n, digits = 2) {
  return typeof n === "number" && Number.isFinite(n) ? n.toFixed(digits) : "–";
}

export const RUN_ORDER = ["1800", "2200", "0000"];
export function runLabel(run) {
  return run ? `${run.slice(0, 2)}:${run.slice(2)}` : "–";
}
