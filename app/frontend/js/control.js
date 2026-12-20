// Control-room screen: plan for the night, selected-stretch details, live proposals and approvals.
import { liveAvailable, startInDemo } from "./settings.js";
import { t, pick, applyI18n, toggleLang, getLang } from "./i18n.js";
import { esc, istTime, istDateTime, nightLabel, fmtP, RUN_ORDER, runLabel } from "./util.js";
import { STRETCHES, stretchById, corridorIndex } from "./stretches.js";
import { reasonFor, speedsFor, signFor, CAP_CAR, CAP_HEAVY } from "./rules.js";
import { signHtml } from "./sign.js";
import { icon } from "./icons.js";
import { auditDetail, auditType } from "./audit.js";
import { corridorSvg } from "./corridor.js";
import { api, AuthRequired } from "./api.js";
import { currentUser } from "./auth.js";
import { renderAuthArea, openSignIn } from "./authui.js";
import {
  loadReplays, demoProposals, demoAudit, demoReport, demoDecide, demoReset, checkEdits, DEMO_STORAGE_KEYS,
} from "./demo.js";

const $ = (id) => document.getElementById(id);
const POLL_MS = 60000;
const LIVE = "__live__";
const SIM_NIGHT = "2025-12-16";

const state = {
  live: false,
  replays: [],
  sample: false,
  source: null, // replay night or LIVE
  plan: null,
  step: null, // null = latest run; else "1800" | "2200" | "0000"
  selected: "MT",
  proposals: [], // pending + recent, newest first
  audit: [],
  knownPending: new Set(),
  editing: null,
  playing: false,
  error: "",
};

// ---------- run / level helpers ----------

function runsFor(st) {
  const map = new Map();
  for (const h of st.history || []) if (h && h.run) map.set(h.run, { ...h });
  if (st.latest && st.latest.run) map.set(st.latest.run, { ...(map.get(st.latest.run) || {}), ...st.latest });
  return RUN_ORDER.filter((r) => map.has(r)).map((r) => map.get(r));
}

function visibleRuns(st) {
  const all = runsFor(st);
  if (!state.step) return all;
  const lim = RUN_ORDER.indexOf(state.step);
  return all.filter((r) => RUN_ORDER.indexOf(r.run) <= lim);
}

function displayLevel(run, earlier) {
  if (!run) return "NONE";
  let lvl = run.level;
  if (!lvl && typeof run.p === "number") lvl = run.p >= 0.6 ? "LIKELY" : run.p >= 0.28 ? "WATCH" : "CLEAR";
  if (lvl === "CLEAR" && earlier.some((e) => e.level === "WATCH" || e.level === "LIKELY")) return "DEESCALATED";
  return lvl || "NONE";
}

function currentFor(st) {
  const runs = visibleRuns(st);
  const cur = runs[runs.length - 1] || null;
  return { runs, cur, level: displayLevel(cur, runs.slice(0, -1)) };
}

function levelBadge(level, p) {
  return `<span class="lvl lvl-${esc(level)}"><span class="lvl-dot" aria-hidden="true"></span>${esc(t("level_" + level))}</span>${
    typeof p === "number" ? ` <span class="lvl-p">${esc(fmtP(p))}</span>` : ""
  }`;
}

function historyText(runs) {
  return runs
    .map((r, i) => {
      const lvl = displayLevel(r, runs.slice(0, i));
      return `<span class="hist-step"><span class="hist-run">${runLabel(r.run)}</span> <span class="lvl-text-${lvl}">${esc(
        t("level_" + lvl)
      )}</span> ${esc(fmtP(r.p))}</span>`;
    })
    .join(' <span class="hist-arrow" aria-label="then">→</span> ');
}

// ---------- header ----------

function renderHeader() {
  const plan = state.plan;
  $("night").textContent = plan ? nightLabel(plan.night, getLang()) : "–";
  const runsDone = new Set();
  if (plan) for (const st of plan.stretches || []) for (const r of visibleRuns(st)) runsDone.add(r.run);
  $("runs").innerHTML = RUN_ORDER.map((r) => {
    const done = runsDone.has(r);
    return `<span class="run-chip ${done ? "is-done" : ""}" title="${esc(t(done ? "run_done" : "run_waiting"))}">${
      icon(done ? "check" : "wait")
    } ${esc(t("run_" + r))}<span class="visually-hidden">: ${esc(t(done ? "run_done" : "run_waiting"))}</span></span>`;
  }).join("");

  const fs = plan && plan.feed_status;
  if (fs) {
    const age = fs.latest_obs_age_min;
    // The server judges freshness per airport (Delhi reports every 30 min, Agra hourly).
    const stale = Boolean(fs.stale);
    $("feed").innerHTML = `<span class="badge ${stale ? "badge-bad" : "badge-ok"}">${stale ? esc(t("feed_stale")) : esc(t("feed_ok"))}</span> <span class="small">${typeof age === "number" ? esc(t("feed_age", { age })) : ""}</span>`;
  } else {
    $("feed").innerHTML = `<span class="badge">${esc(t("feed_none"))}</span>`;
  }

  const badge = $("mode-badge");
  badge.textContent = state.live ? t("mode_live") : t("mode_demo");
  badge.className = `badge ${state.live ? "badge-live" : "badge-demo"}`;
  $("sample-banner").hidden = !(state.sample && !state.live);
  renderAuthArea($("auth-area"), { demo: !state.live, onChange: () => refreshOfficer(true) });
}

// ---------- replay bar ----------

function renderReplayBar() {
  const sel = $("replay-select");
  const opts = [];
  if (liveAvailable()) opts.push(`<option value="${LIVE}">${esc(t("replay_live"))}</option>`);
  for (const r of state.replays) {
    opts.push(`<option value="${esc(r.night)}">${esc(nightLabel(r.night, getLang()))} · ${esc(r.title || "")}</option>`);
  }
  sel.innerHTML = opts.join("");
  sel.value = state.source || "";
  const stepEnabled = !state.live;
  document.querySelectorAll(".step-btn").forEach((b) => {
    b.disabled = !stepEnabled || state.playing;
    b.setAttribute("aria-pressed", String((state.step || "0000") === b.dataset.step));
  });
  $("step-group").hidden = state.live;
  $("step-play").disabled = !stepEnabled || state.playing;
  $("reset").hidden = state.live;
  const replay = state.replays.find((r) => r.night === state.source);
  $("story").textContent = replay ? (getLang() === "hi" ? replay.story_hi || replay.story_en : replay.story_en) || "" : "";
}

// ---------- plan table ----------

function sortedStretches() {
  return [...((state.plan && state.plan.stretches) || [])].sort((a, b) => corridorIndex(a.id) - corridorIndex(b.id));
}

function stretchTags(st, cur) {
  const tags = [];
  if (cur && cur.run === "0000" && cur.onset_tag) {
    tags.push(`<span class="tag tag-onset">${esc(t("onset_" + cur.onset_tag))}</span>`);
  }
  if (st.extrapolated) tags.push(`<span class="tag tag-extrap" title="${esc(t("badge_extrap_title"))}">${esc(t("badge_extrap"))}</span>`);
  if (cur && cur.forecast_missing) tags.push(`<span class="tag tag-missing" title="${esc(t("badge_fc_missing_title"))}">${esc(t("badge_fc_missing"))}</span>`);
  if (cur && cur.obs_missing) tags.push(`<span class="tag tag-missing" title="${esc(t("badge_missing_title"))}">${esc(t("badge_missing"))}</span>`);
  return tags.join(" ");
}

function renderPlan() {
  const box = $("plan");
  box.setAttribute("aria-busy", "false");
  if (state.error) {
    box.innerHTML = `<p class="form-error" role="alert">${esc(t("load_failed", { msg: state.error }))}</p>`;
    return;
  }
  if (!state.plan) return;
  const rows = sortedStretches().map((st) => {
    const { runs, cur, level } = currentFor(st);
    const s = stretchById(st.id);
    const name = pick(st.name ? st : s, "name");
    return `<tr class="${st.id === state.selected ? "is-selected" : ""}" data-stretch="${esc(st.id)}">
      <th scope="row">
        <button type="button" class="row-btn" data-select="${esc(st.id)}" aria-pressed="${st.id === state.selected}">
          <span class="row-name">${esc(name)}</span><span class="row-km">km ${s.km_from}–${s.km_to} · ${esc(st.station || s.station)}</span>
        </button>
      </th>
      <td class="chance">${levelBadge(level, cur ? cur.p : undefined)}</td>
      <td class="hist">${runs.length ? historyText(runs) : "–"}</td>
      <td class="tags">${stretchTags(st, cur)}</td>
    </tr>`;
  });
  box.innerHTML = `<div class="table-wrap"><table class="plan-table">
    <caption class="visually-hidden">${esc(t("plan_title"))}</caption>
    <thead><tr><th scope="col">${esc(t("col_stretch"))}</th><th scope="col">${esc(t("col_level"))}</th>
    <th scope="col">${esc(t("col_history"))}</th><th scope="col">${esc(t("col_tags"))}</th></tr></thead>
    <tbody>${rows.join("")}</tbody></table></div>`;
}

function renderCorridor() {
  const byId = {};
  for (const st of sortedStretches()) {
    const { cur, level } = currentFor(st);
    byId[st.id] = { level, p: cur ? cur.p : undefined };
  }
  const markers = state.proposals
    .filter((p) => p.status === "PENDING" || p.status === "APPROVED")
    .map((p) => ({ stretch_id: p.stretch_id, mode: p.mode, km: p.km, label: `${t("mode_" + p.mode)} · ${p.visibility_m} m` }));
  $("corridor").innerHTML = corridorSvg(byId, state.selected, markers);
}

// ---------- selected stretch ----------

function reasonLine(speedCar, vis, road = "dry") {
  const r = reasonFor(speedCar, vis, road);
  return t("reason_line", { v: speedCar, d: r.stop_dist_at_speed_m, cap: CAP_CAR, dc: r.stop_dist_at_cap_m });
}

function renderSelected() {
  const st = sortedStretches().find((s) => s.id === state.selected);
  const s = stretchById(state.selected);
  $("selected-name").textContent = `${pick(s, "name")} (km ${s.km_from}–${s.km_to})`;
  const box = $("selected");
  if (!st) {
    box.innerHTML = "";
    return;
  }
  const { runs, cur, level } = currentFor(st);
  const reasons = (cur && cur.top_reasons) || [];
  const reasonsHtml = reasons.length
    ? `<ol class="reasons">${reasons
        .slice(0, 3)
        .map((r) => {
          const up = r.direction === "raises";
          const val = r.value !== undefined && r.value !== null ? ` <span class="muted">(${esc(r.value)}${r.unit ? " " + esc(r.unit) : ""})</span>` : "";
          return `<li class="${up ? "r-up" : "r-down"}"><span class="r-arrow" aria-hidden="true">${icon(up ? "up" : "down")}</span>
            <span>${esc(pick(r, "label") || r.feature)}${val}</span>
            <span class="r-dir">${esc(t(up ? "raises" : "lowers"))}</span></li>`;
        })
        .join("")}</ol>`
    : `<p class="muted small">${esc(t("no_reasons"))}</p>`;

  let draft = cur && cur.draft;
  let draftNote = "";
  if (!draft && (level === "WATCH" || level === "LIKELY")) {
    // Earlier runs may not carry a draft: prepare one from the rules with the standard 50 m assumption.
    const sp = speedsFor(50, "dry");
    draft = { ...sp, visibility_assumed_m: 50, sign: signFor("SPEED", s, sp.speed_car) };
    draftNote = `<p class="small muted">Draft from the speed rules (50 m assumed).</p>`;
  }
  const draftHtml = draft
    ? `<div class="speeds">
        <div class="speed"><span class="speed-label">${esc(t("cars"))}</span><span class="speed-num">${esc(draft.speed_car)}</span><span class="speed-unit">${esc(t("kmh"))}</span><span class="speed-cap">${esc(t("cap", { v: CAP_CAR }))}</span></div>
        <div class="speed"><span class="speed-label">${esc(t("heavy"))}</span><span class="speed-num">${esc(draft.speed_heavy)}</span><span class="speed-unit">${esc(t("kmh"))}</span><span class="speed-cap">${esc(t("cap", { v: CAP_HEAVY }))}</span></div>
      </div>
      <p class="reason-line">${esc(reasonLine(draft.speed_car, draft.visibility_assumed_m || 50))} ${esc(
        t("reason_line_vis", { vis: draft.visibility_assumed_m || 50 })
      )}</p>${draftNote}
      <h4>${esc(t("sign_preview"))}</h4>
      ${signHtml(draft.sign || signFor("SPEED", s, draft.speed_car))}`
    : `<p class="muted">${esc(t("no_draft"))}</p>`;

  box.innerHTML = `
    <div class="sel-head">${levelBadge(level, cur ? cur.p : undefined)}
      <span class="small muted">${cur ? `${esc(t("run_" + cur.run))} · ${esc(istDateTime(cur.issued_at))}` : ""}</span></div>
    <p class="sel-hist">${runs.length > 1 ? historyText(runs) : ""}</p>
    <div class="tags">${stretchTags(st, cur)}</div>
    <div class="sel-grid">
      <div><h3>${esc(t("reasons"))}</h3>${reasonsHtml}</div>
      <div><h3>${esc(t("draft"))}</h3>${draftHtml}</div>
    </div>`;
}

// ---------- proposals ----------

function speedsBlock(p) {
  const noNumber = p.mode === "STOP_CONVOY" || p.mode === "SENSOR_CHECK" || p.mode === "QUEUE_WARNING";
  if (noNumber || p.speed_car === null || p.speed_car === undefined) {
    return `<p class="big-action">${p.mode === "SENSOR_CHECK" ? esc(t("mode_SENSOR_CHECK")) : "STOP / CONVOY"}</p>`;
  }
  return `<div class="speeds">
    <div class="speed"><span class="speed-label">${esc(t("cars"))}</span><span class="speed-num">${esc(p.speed_car)}</span><span class="speed-unit">${esc(t("kmh"))}</span><span class="speed-cap">${esc(t("cap", { v: p.seasonal_cap_car ?? CAP_CAR }))}</span></div>
    <div class="speed"><span class="speed-label">${esc(t("heavy"))}</span><span class="speed-num">${esc(p.speed_heavy)}</span><span class="speed-unit">${esc(t("kmh"))}</span><span class="speed-cap">${esc(t("cap", { v: p.seasonal_cap_heavy ?? CAP_HEAVY }))}</span></div>
  </div>`;
}

function proposalReason(p) {
  const r = p.reason || {};
  if (p.speed_car && r.stop_dist_at_speed_m) {
    return t("reason_line", { v: p.speed_car, d: r.stop_dist_at_speed_m, cap: p.seasonal_cap_car ?? CAP_CAR, dc: r.stop_dist_at_cap_m });
  }
  if (p.mode === "QUEUE_WARNING") {
    return `Stopped traffic reported in ${p.visibility_m} m visibility: warn drivers to stop or follow the convoy, to prevent a secondary rear-end pile-up.`;
  }
  if (p.mode === "STOP_CONVOY") {
    return `Visibility ${p.visibility_m} m is below 50 m: stop / convoy rule, no number on the sign. At the ${
      p.seasonal_cap_car ?? CAP_CAR
    } km/h cap a car needs ${r.stop_dist_at_cap_m ?? "–"} m.`;
  }
  return "";
}

// One player outside the page markup, so the 60-second refresh never cuts the announcement off.
const player = new Audio();
let playingId = null;

/** Play button for the Polly recording. An officer's edit changes the sign but not the recording, so it is hidden then. */
function audioButton(p) {
  if (!p.audio_url || (p.sign && p.sign.generated_by === "officer")) return "";
  const on = playingId === p.proposal_id;
  return `<div class="btn-row"><button type="button" class="btn btn-small" data-audio="${esc(p.proposal_id)}" aria-pressed="${on}">${
    on ? `${icon("stop")}${esc(t("audio_stop"))}` : `${icon("play")}${esc(t("audio_play"))}`
  }</button></div>`;
}

function stopAudio() {
  player.pause();
  playingId = null;
  renderProposals();
}

async function toggleAudio(id) {
  if (playingId === id) return stopAudio();
  const p = state.proposals.find((x) => x.proposal_id === id);
  if (!p) return;
  playingId = id;
  player.src = p.audio_url;
  renderProposals();
  try {
    await player.play();
  } catch (err) {
    if (err.name === "AbortError") return; // stopped or switched before it started
    stopAudio();
    const btn = document.querySelector(`[data-audio="${CSS.escape(id)}"]`);
    if (btn) btn.textContent = t("audio_failed");
  }
}

function stepDownHtml(p) {
  if (!p.step_down || !p.step_down.length) return "";
  return `<h4>${esc(t("step_down"))}</h4><ul class="stepdown">${p.step_down
    .map((sd) => {
      const s = stretchById(sd.stretch_id);
      return `<li><strong>${esc(pick(s, "name"))}</strong>: ${esc(t("cars"))} ${esc(sd.speed_car)} / ${esc(t("heavy"))} ${esc(
        sd.speed_heavy
      )} ${esc(t("kmh"))} · <span class="led-inline">${esc(getLang() === "hi" ? sd.text_hi || sd.text_en : sd.text_en)}</span></li>`;
    })
    .join("")}</ul>`;
}

function proposalCard(p) {
  const s = stretchById(p.stretch_id);
  const sim = p.simulated ? `<span class="tag tag-sim">${esc(t("simulated"))}</span>` : "";
  const editing = state.editing === p.proposal_id;
  const canSpeedEdit = p.speed_car !== null && p.speed_car !== undefined && p.mode === "SPEED";
  const actions = editing
    ? `<form class="edit-form" data-edit-form="${esc(p.proposal_id)}" novalidate>
        <p class="small">${esc(t("edit_hint"))}</p>
        ${
          canSpeedEdit
            ? `<div class="edit-grid">
                <label>${esc(t("cars"))} (≤ ${esc(p.speed_car)})<input type="number" name="speed_car" min="0" max="${esc(p.speed_car)}" step="5" value="${esc(p.speed_car)}" required></label>
                <label>${esc(t("heavy"))} (≤ ${esc(p.speed_heavy)})<input type="number" name="speed_heavy" min="0" max="${esc(p.speed_heavy)}" step="5" value="${esc(p.speed_heavy)}" required></label>
              </div>`
            : ""
        }
        <label>${esc(t("note"))}<input name="note" maxlength="200"></label>
        <p class="form-error" role="alert" data-edit-error></p>
        <div class="btn-row">
          <button type="submit" class="btn btn-approve">${esc(t("save_approve"))}</button>
          <button type="button" class="btn" data-cancel-edit>${esc(t("cancel"))}</button>
        </div>
      </form>`
    : `<div class="btn-row decision-row">
        <button type="button" class="btn btn-approve" data-decide="approve" data-id="${esc(p.proposal_id)}">${icon("check")}${esc(t("approve"))}</button>
        <button type="button" class="btn" data-decide="edit" data-id="${esc(p.proposal_id)}">${icon("edit")}${esc(t("edit_approve"))}</button>
        <button type="button" class="btn btn-reject" data-decide="reject" data-id="${esc(p.proposal_id)}">${icon("close")}${esc(t("reject"))}</button>
      </div>
      <p class="form-error" role="alert" data-card-error="${esc(p.proposal_id)}"></p>`;
  const isNew = !state.knownPending.has(p.proposal_id);
  return `<article class="proposal mode-${esc(p.mode)}${isNew ? " is-new" : ""}" data-proposal="${esc(p.proposal_id)}">
    <header class="proposal-head">
      <span class="mode-label">${esc(t("mode_" + p.mode))}</span> ${sim}
      <span class="proposal-where">${esc(pick(s, "name"))} · km ${s.km_from}–${s.km_to}</span>
      <span class="small muted">${esc(istTime(p.created_at))}</span>
    </header>
    <p class="small">${esc(
      t("reported", { vis: p.visibility_m, road: t("road_" + (p.road || "dry")), who: `${p.reporter || "?"} (${p.source || "patrol"})` })
    )}${p.queue_ahead ? ` · <strong>${esc(t("queue_yes"))}</strong>` : ""}</p>
    ${speedsBlock(p)}
    <p class="reason-line">${esc(proposalReason(p))}</p>
    ${stepDownHtml(p)}
    <h4>${esc(t("sign_preview"))}</h4>
    ${signHtml(p.sign)}
    ${audioButton(p)}
    ${actions}
  </article>`;
}

function decidedItem(p) {
  const s = stretchById(p.stretch_id);
  const status = p.status || "PENDING";
  const speeds = p.speed_car ? ` · ${p.speed_car}/${p.speed_heavy} ${t("kmh")}` : "";
  return `<li class="decided decided-${esc(status)}">
    <span class="status-pill status-${esc(status)}">${esc(t("status_" + status))}</span>
    ${p.simulated ? `<span class="tag tag-sim">${esc(t("simulated"))}</span>` : ""}
    <strong>${esc(pick(s, "name"))}</strong> · ${esc(t("mode_" + p.mode))}${esc(speeds)}
    <span class="small muted">${p.decided_by ? esc(t("decided", { status: t("status_" + status), who: p.decided_by, time: istTime(p.decided_at) })) : ""}</span>
    ${status === "APPROVED" && p.sign ? `<div class="mini-sign">${signHtml(p.sign, { hideSource: true })}${audioButton(p)}</div>` : ""}
  </li>`;
}

function renderProposals() {
  const pending = state.proposals.filter((p) => p.status === "PENDING");
  const decided = state.proposals.filter((p) => p.status !== "PENDING").slice(0, 6);
  $("proposals").innerHTML = pending.length
    ? pending.map(proposalCard).join("")
    : `<p class="muted">${esc(t("proposals_none"))}</p>`;
  $("decided").innerHTML = decided.length ? `<ul class="decided-list">${decided.map(decidedItem).join("")}</ul>` : `<p class="muted">${esc(t("decided_none"))}</p>`;

  // Announce proposals that are new since the last render.
  const newOnes = pending.filter((p) => !state.knownPending.has(p.proposal_id));
  if (newOnes.length && state.knownPending.size + newOnes.length > 0 && state.announceReady) {
    const p = newOnes[0];
    $("announcer").textContent = `${t("proposals_title")}: ${pick(stretchById(p.stretch_id), "name")} · ${t("mode_" + p.mode)}${
      p.speed_car ? ` · ${p.speed_car} ${t("kmh")}` : ""
    }`;
  }
  state.knownPending = new Set(pending.map((p) => p.proposal_id));
  state.announceReady = true;

  const sim = $("simulate-area");
  if (!state.live && state.source === SIM_NIGHT) {
    sim.innerHTML = `<p class="small sim-note">${esc(t("simulate_note"))}</p>
      <button type="button" class="btn btn-primary btn-wide" id="simulate">${esc(t("simulate_btn"))}</button>`;
  } else {
    sim.innerHTML = "";
  }
}

function renderAudit() {
  const list = $("audit");
  list.innerHTML = state.audit.length
    ? state.audit
        .slice(0, 30)
        .map(
          (e) => `<li><span class="audit-time">${esc(istTime(e.time))}</span>
          <span class="audit-type type-${esc(e.type)}">${esc(auditType(e.type))}</span>
          <span>${e.simulated ? `<span class="tag tag-sim">${esc(t("simulated"))}</span>` : ""} ${esc(e.actor === "system" ? t("actor_system") : e.actor || "")}${e.stretch_id ? ` · ${esc(pick(stretchById(e.stretch_id), "name"))}` : ""}</span>
          <span class="muted">${esc(auditDetail(e))}</span></li>`
        )
        .join("")
    : `<li class="muted audit-empty">${esc(t("audit_none"))}</li>`;
}

function renderFooter() {
  const parts = [];
  if (state.plan && state.plan.generated_at) parts.push(t("plan_generated", { time: istDateTime(state.plan.generated_at) }));
  parts.push(t("times_ist"));
  $("footer-info").textContent = parts.join(" ");
}

function renderAll() {
  applyI18n();
  renderHeader();
  renderReplayBar();
  renderPlan();
  renderCorridor();
  renderSelected();
  renderProposals();
  renderAudit();
  renderFooter();
}

// ---------- data loading ----------

function loadDemoState() {
  const night = state.plan ? state.plan.night : state.source;
  state.proposals = demoProposals(night);
  state.audit = demoAudit(night);
}

async function loadLive() {
  try {
    const [plan, pend, all] = await Promise.all([
      api.plan(),
      api.proposals("PENDING"),
      api.allProposals().catch(() => ({ proposals: [] })),
    ]);
    state.plan = plan;
    const byId = new Map();
    for (const p of [...(pend.proposals || []), ...(all.proposals || [])]) byId.set(p.proposal_id, p);
    state.proposals = [...byId.values()].sort((a, b) => (a.created_at < b.created_at ? 1 : -1));
    const audit = await api.audit(plan.night).catch(() => ({ events: [] }));
    state.audit = (audit.events || []).sort((a, b) => (a.time < b.time ? 1 : -1));
    state.error = "";
  } catch (err) {
    state.error = err.message || String(err);
  }
}

function selectSource(value) {
  state.source = value;
  state.step = null;
  state.editing = null;
  state.error = "";
  if (value === LIVE) {
    state.live = true;
    state.plan = null;
    refreshOfficer();
    renderAll();
    loadLive().then(renderAll);
    return;
  }
  state.live = false;
  const replay = state.replays.find((r) => r.night === value) || state.replays[0];
  state.plan = replay ? replay.plan : null;
  if (replay) {
    state.source = replay.night;
    try {
      localStorage.setItem("kohra.demo.night", replay.night);
    } catch {
      /* ignore */
    }
  }
  state.knownPending = new Set(demoProposals(state.source).filter((p) => p.status === "PENDING").map((p) => p.proposal_id));
  loadDemoState();
  renderAll();
}

// ---------- actions ----------

/** Fill the officer name from the sign-in; `signInChanged` replaces the previous person's name. */
function refreshOfficer(signInChanged = false) {
  const input = $("officer");
  if (signInChanged) {
    sessionStorage.removeItem("kohra.officer");
    input.value = "";
  }
  if (!input.value) {
    const user = state.live ? currentUser() : null;
    input.value = sessionStorage.getItem("kohra.officer") || user || "";
  }
}

function officerName() {
  const v = $("officer").value.trim();
  if (v) sessionStorage.setItem("kohra.officer", v);
  return v;
}

function cardError(id, msg) {
  const el = document.querySelector(`[data-card-error="${CSS.escape(id)}"]`) || document.querySelector(`[data-edit-form="${CSS.escape(id)}"] [data-edit-error]`);
  if (el) el.textContent = msg;
}

async function decide(id, decision) {
  if (state.live) {
    try {
      await api.decide(id, decision);
    } catch (err) {
      if (err instanceof AuthRequired) {
        cardError(id, t("sign_in_needed"));
        if (await openSignIn()) {
          renderHeader();
          refreshOfficer(true);
          return decide(id, decision);
        }
        return false;
      }
      cardError(id, err.message);
      return false;
    }
    await loadLive();
  } else {
    try {
      demoDecide(id, decision);
    } catch (err) {
      cardError(id, err.message === "raise_not_allowed" ? t("err_raise") : err.message);
      return false;
    }
    loadDemoState();
  }
  state.editing = null;
  renderAll();
  return true;
}

function simulateReport() {
  // The 16 Dec 2025 pile-up was near milestone 127 in the Mathura stretch.
  const p = demoReport(
    { stretch_id: "MT", visibility_m: 50, road: "dry", queue_ahead: false, source: "patrol", reporter: "Patrol 7 (simulated)", note: "km 127" },
    state.source
  );
  const all = JSON.parse(localStorage.getItem(DEMO_STORAGE_KEYS[0]) || "[]");
  const mine = all.find((x) => x.proposal_id === p.proposal_id);
  if (mine) {
    mine.km = 127;
    localStorage.setItem(DEMO_STORAGE_KEYS[0], JSON.stringify(all));
  }
  state.selected = "MT";
  loadDemoState();
  renderAll();
  document.querySelector(`[data-proposal="${CSS.escape(p.proposal_id)}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function stepThrough() {
  if (state.playing || state.live) return;
  state.playing = true;
  const delay = Number(new URLSearchParams(location.search).get("stepms")) || 2500;
  for (const run of RUN_ORDER) {
    state.step = run;
    renderAll();
    await sleep(delay);
  }
  state.playing = false;
  state.step = null;
  renderAll();
}

function bindEvents() {
  $("lang").addEventListener("click", toggleLang);
  document.addEventListener("langchange", renderAll);
  $("replay-select").addEventListener("change", (e) => selectSource(e.target.value));
  $("step-play").addEventListener("click", stepThrough);
  $("reset").addEventListener("click", () => {
    demoReset(state.source);
    state.knownPending = new Set();
    loadDemoState();
    renderAll();
  });
  $("officer").addEventListener("change", officerName);
  player.addEventListener("ended", stopAudio);

  document.addEventListener("click", async (e) => {
    const stepBtn = e.target.closest(".step-btn");
    if (stepBtn && !stepBtn.disabled) {
      state.step = stepBtn.dataset.step === "0000" ? null : stepBtn.dataset.step;
      renderAll();
      return;
    }
    const sel = e.target.closest("[data-select]");
    if (sel) {
      state.selected = sel.dataset.select;
      renderAll();
      document.querySelector(`[data-select="${CSS.escape(state.selected)}"]`)?.focus();
      return;
    }
    const seg = e.target.closest(".cor-seg");
    if (seg) {
      state.selected = seg.dataset.stretch;
      renderAll();
      return;
    }
    if (e.target.closest("#simulate")) {
      simulateReport();
      return;
    }
    if (e.target.closest("[data-cancel-edit]")) {
      state.editing = null;
      renderProposals();
      return;
    }
    const audioBtn = e.target.closest("[data-audio]");
    if (audioBtn) {
      toggleAudio(audioBtn.dataset.audio);
      return;
    }
    const btn = e.target.closest("[data-decide]");
    if (btn) {
      const id = btn.dataset.id;
      const officer = officerName();
      if (!officer) {
        cardError(id, t("err_officer"));
        $("officer").focus();
        return;
      }
      if (btn.dataset.decide === "edit") {
        state.editing = id;
        renderProposals();
        document.querySelector(`[data-edit-form="${CSS.escape(id)}"] input`)?.focus();
        return;
      }
      btn.disabled = true;
      const ok = await decide(id, { action: btn.dataset.decide, officer });
      if (!ok) btn.disabled = false;
    }
  });

  document.addEventListener("submit", async (e) => {
    const form = e.target.closest("[data-edit-form]");
    if (!form) return;
    e.preventDefault();
    const id = form.dataset.editForm;
    const p = state.proposals.find((x) => x.proposal_id === id);
    const officer = officerName();
    const errEl = form.querySelector("[data-edit-error]");
    if (!officer) {
      errEl.textContent = t("err_officer");
      return;
    }
    const f = new FormData(form);
    const edits = {};
    if (f.has("speed_car")) {
      edits.speed_car = Number(f.get("speed_car"));
      edits.speed_heavy = Number(f.get("speed_heavy"));
      try {
        checkEdits(p, edits);
      } catch {
        errEl.textContent = t("err_raise");
        return;
      }
      const s = stretchById(p.stretch_id);
      const newSign = signFor(p.mode === "QUEUE_WARNING" ? "QUEUE_WARNING" : "SPEED", s, edits.speed_car);
      edits.sign = { action_en: newSign.action_en, action_hi: newSign.action_hi };
    }
    await decide(id, { action: "edit_approve", officer, note: String(f.get("note") || "") || undefined, edits });
  });

  // Number inputs: refuse a value above the proposal as soon as it is typed.
  document.addEventListener("input", (e) => {
    const inp = e.target;
    if (!inp.matches || !inp.matches(".edit-form input[type=number]")) return;
    const max = Number(inp.max);
    const errEl = inp.closest("form").querySelector("[data-edit-error]");
    if (Number(inp.value) > max) {
      inp.setAttribute("aria-invalid", "true");
      errEl.textContent = t("err_raise");
    } else {
      inp.removeAttribute("aria-invalid");
      errEl.textContent = "";
    }
  });

  // Simulated patrol reports sent from patrol.html in another tab of the same browser.
  window.addEventListener("storage", (e) => {
    if (!state.live && DEMO_STORAGE_KEYS.includes(e.key)) {
      loadDemoState();
      renderAll();
    }
  });

  // Keyboard: left/right arrows move the selection along the corridor when focus is in the plan table.
  $("plan").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const ids = STRETCHES.map((s) => s.id);
    const i = ids.indexOf(state.selected);
    const next = ids[Math.max(0, Math.min(ids.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))];
    if (next !== state.selected) {
      e.preventDefault();
      state.selected = next;
      renderAll();
      document.querySelector(`[data-select="${CSS.escape(next)}"]`)?.focus();
    }
  });
}

async function init() {
  applyI18n();
  bindEvents();
  refreshOfficer();
  try {
    const r = await loadReplays();
    state.replays = r.replays;
    state.sample = r.sample;
  } catch (err) {
    state.replays = [];
    if (startInDemo()) state.error = err.message;
  }
  const params = new URLSearchParams(location.search);
  const wanted = params.get("night");
  if (startInDemo()) {
    selectSource(wanted && state.replays.some((r) => r.night === wanted) ? wanted : state.replays[0] && state.replays[0].night);
  } else {
    selectSource(LIVE);
  }
  setInterval(() => {
    if (state.live) loadLive().then(renderAll);
  }, POLL_MS);
}

init();

