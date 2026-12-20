// One readable line for an audit event. Replay events carry plain text; API events carry an object (CONTRACT.md section 7).
import { t } from "./i18n.js";
import { runLabel } from "./util.js";

const LEVELS = ["LIKELY", "WATCH", "DEESCALATED", "CLEAR"];

function speeds(d) {
  return d.speed_car ? `${t("cars")} ${d.speed_car} / ${t("heavy")} ${d.speed_heavy} ${t("kmh")}` : "";
}

const FORMAT = {
  REPORT_RECEIVED: (d) => [
    t("reported", { vis: d.visibility_m, road: t("road_" + (d.road || "dry")), who: `${d.reporter || "?"} (${d.source || "patrol"})` }),
    d.queue_ahead ? t("queue_yes") : "",
  ],
  PROPOSAL_CREATED: (d) => [t("mode_" + d.mode), speeds(d)],
  PROPOSAL_APPROVED: (d) => [speeds(d), d.action === "edit_approve" ? t("audit_edited") : "", d.note],
  PROPOSAL_REJECTED: (d) => [d.note],
  PROPOSAL_EXPIRED: () => [t("audit_expired")],
  SIGN_PUBLISHED: (d) => [t("mode_" + d.mode), speeds(d)],
  LEVEL_CHANGE: (d) => [`${runLabel(d.run)}: ${d.from ? t("level_" + d.from) : "–"} → ${t("level_" + d.to)}`],
  RUN_COMPLETED: (d) => {
    const all = Object.values(d.levels || {});
    const counts = LEVELS.map((l) => [l, all.filter((x) => x === l).length]).filter(([, n]) => n);
    return [runLabel(d.run), counts.map(([l, n]) => `${n} ${t("level_" + l)}`).join(", "), d.stale ? t("feed_stale") : ""];
  },
  SCORECARD_UPDATED: (d) => [d.night],
};

/** Plain name for an event type; unknown types are shown as they are. */
export function auditType(type) {
  const key = `audit_type_${type}`;
  const label = t(key);
  return label === key ? type : label;
}

export function auditDetail(event) {
  const d = event.detail;
  if (!d) return "";
  if (typeof d !== "object") return String(d);
  const format = FORMAT[event.type];
  return format ? format(d).filter(Boolean).join(" · ") : "";
}
