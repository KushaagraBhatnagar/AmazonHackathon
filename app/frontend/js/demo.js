// Replay (demo) mode: plays real nights from data/replays.json without the backend.
// Simulated patrol reports and decisions are kept in this browser only (localStorage) and are labelled
// "Simulated" on screen. Nothing is sent anywhere.
import { buildProposal } from "./rules.js";

const P_KEY = "kohra.demo.proposals";
const A_KEY = "kohra.demo.audit";

async function fetchJson(url) {
  const res = await fetch(url, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

/** Prefer the real file; fall back to the clearly labelled sample. */
async function loadPreferred(real, sample) {
  try {
    const data = await fetchJson(real);
    return { data, sample: false, file: real };
  } catch {
    const data = await fetchJson(sample);
    return { data, sample: true, file: sample };
  }
}

export async function loadReplays() {
  const r = await loadPreferred("data/replays.json", "data/replays.sample.json");
  const replays = Array.isArray(r.data.replays) ? r.data.replays : [];
  return { replays, sample: r.sample, file: r.file };
}

export async function loadScorecard() {
  const r = await loadPreferred("data/scorecard.json", "data/scorecard.sample.json");
  return { scorecard: r.data, sample: r.sample, file: r.file };
}

function read(key) {
  try {
    return JSON.parse(localStorage.getItem(key) || "[]");
  } catch {
    return [];
  }
}

function write(key, value) {
  localStorage.setItem(key, JSON.stringify(value));
}

export function demoProposals(night) {
  return read(P_KEY)
    .filter((p) => !night || p.night === night)
    .sort((a, b) => (a.created_at < b.created_at ? 1 : -1));
}

export function demoAudit(night) {
  return read(A_KEY)
    .filter((e) => !night || e.night === night)
    .sort((a, b) => (a.time < b.time ? 1 : -1));
}

function addAudit(event) {
  const all = read(A_KEY);
  all.push({ time: new Date().toISOString(), simulated: true, ...event });
  write(A_KEY, all);
}

export function demoReport(report, night) {
  const proposal = { ...buildProposal(report), night };
  const all = read(P_KEY);
  all.push(proposal);
  write(P_KEY, all);
  addAudit({
    night, type: "REPORT", actor: report.reporter || "Patrol", stretch_id: report.stretch_id,
    detail: `${report.visibility_m} m, road ${report.road}${report.queue_ahead ? ", queue ahead" : ""} → ${proposal.mode}`,
  });
  return proposal;
}

/** Throws if an edit raises any speed above the proposal. Same check as the server. */
export function checkEdits(proposal, edits) {
  if (!edits) return;
  for (const k of ["speed_car", "speed_heavy"]) {
    if (edits[k] === undefined || edits[k] === null) continue;
    const v = Number(edits[k]);
    if (!Number.isFinite(v) || v < 0) throw new Error("invalid_speed");
    if (proposal[k] === null || proposal[k] === undefined || v > proposal[k]) throw new Error("raise_not_allowed");
  }
}

export function demoDecide(id, decision) {
  const all = read(P_KEY);
  const p = all.find((x) => x.proposal_id === id);
  if (!p) throw new Error("Proposal not found");
  if (p.status !== "PENDING") throw new Error(`Proposal is already ${p.status}`);
  if (decision.action === "edit_approve") {
    checkEdits(p, decision.edits);
    const e = decision.edits || {};
    if (e.speed_car !== undefined) p.speed_car = Number(e.speed_car);
    if (e.speed_heavy !== undefined) p.speed_heavy = Number(e.speed_heavy);
    if (e.sign) p.sign = { ...p.sign, ...e.sign };
  }
  p.status = decision.action === "reject" ? "REJECTED" : "APPROVED";
  p.decided_by = decision.officer;
  p.decided_at = new Date().toISOString();
  p.decision_note = decision.note || null;
  write(P_KEY, all);
  addAudit({
    night: p.night, type: p.status, actor: decision.officer, stretch_id: p.stretch_id,
    detail:
      p.status === "APPROVED"
        ? `${p.mode}${p.speed_car ? ` cars ${p.speed_car} / heavy ${p.speed_heavy} km/h` : ""}${
            decision.action === "edit_approve" ? " (edited)" : ""
          }`
        : decision.note || "rejected",
  });
  return p;
}

export function demoReset(night) {
  write(P_KEY, read(P_KEY).filter((p) => p.night !== night));
  write(A_KEY, read(A_KEY).filter((e) => e.night !== night));
}

export const DEMO_STORAGE_KEYS = [P_KEY, A_KEY];
