// Patrol form: one visibility report per submit. Live mode posts to the API; replay mode simulates locally.
import { startInDemo } from "./settings.js";
import { t, pick, applyI18n, toggleLang } from "./i18n.js";
import { esc, istTime } from "./util.js";
import { STRETCHES, stretchById } from "./stretches.js";
import { signHtml } from "./sign.js";
import { api, AuthRequired } from "./api.js";
import { renderAuthArea, openSignIn } from "./authui.js";
import { demoReport, demoProposals, DEMO_STORAGE_KEYS } from "./demo.js";

const $ = (id) => document.getElementById(id);
const demo = startInDemo();
const form = { road: "dry", queue: false };
let lastProposal = null;
let pollTimer = null;

function demoNight() {
  try {
    return localStorage.getItem("kohra.demo.night") || "2025-12-16";
  } catch {
    return "2025-12-16";
  }
}

function renderStatic() {
  applyI18n();
  const sel = $("stretch");
  const cur = sel.value || sessionStorage.getItem("kohra.patrol.stretch") || "MT";
  sel.innerHTML = STRETCHES.map(
    (s) => `<option value="${s.id}">${esc(pick(s, "name"))} · km ${s.km_from}–${s.km_to}</option>`
  ).join("");
  sel.value = cur;
  $("mode-badge").textContent = demo ? t("mode_demo") : t("mode_live");
  $("mode-badge").className = `badge ${demo ? "badge-demo" : "badge-live"}`;
  $("demo-note").hidden = !demo;
  $("queue").setAttribute("aria-pressed", String(form.queue));
  $("queue-state").textContent = t(form.queue ? "patrol_queue_on" : "patrol_queue_off");
  document.querySelectorAll("[data-road]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.road === form.road)));
  const v = Number($("vis").value);
  document.querySelectorAll("[data-vis]").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.vis) === v && $("vis").value !== "")));
  renderAuthArea($("auth-area"), { demo });
  renderResult();
}

function renderResult() {
  const box = $("result");
  const p = lastProposal;
  if (!p) {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const s = stretchById(p.stretch_id);
  const speeds = p.speed_car && p.mode === "SPEED" ? `${t("cars")} ${p.speed_car} / ${t("heavy")} ${p.speed_heavy} ${t("kmh")}` : "STOP / CONVOY";
  box.innerHTML = `
    <h3>${esc(t("patrol_status"))}: <span class="status-pill status-${esc(p.status)}">${esc(t("status_" + p.status))}</span>
      ${p.simulated ? `<span class="tag tag-sim">${esc(t("simulated"))}</span>` : ""}</h3>
    <p><strong>${esc(pick(s, "name"))}</strong> · ${esc(t("mode_" + p.mode))}</p>
    <p class="small">${esc(speeds)} · ${esc(istTime(p.created_at))}</p>
    ${p.decided_by ? `<p class="small">${esc(t("decided", { status: t("status_" + p.status), who: p.decided_by, time: istTime(p.decided_at) }))}</p>` : ""}
    ${signHtml(p.sign, { hideSource: true })}`;
}

async function refreshStatus() {
  if (!lastProposal) return;
  if (demo) {
    const found = demoProposals().find((x) => x.proposal_id === lastProposal.proposal_id);
    if (found) lastProposal = found;
  } else {
    try {
      const all = await api.allProposals();
      const found = (all.proposals || []).find((x) => x.proposal_id === lastProposal.proposal_id);
      if (found) lastProposal = found;
    } catch {
      /* keep the last known status */
    }
  }
  renderResult();
}

async function submit(e) {
  e.preventDefault();
  const err = $("form-error");
  err.textContent = "";
  const raw = $("vis").value.trim();
  const vis = Number(raw);
  if (raw === "" || !Number.isFinite(vis) || vis < 0 || vis > 5000) {
    err.textContent = t("patrol_vis_invalid");
    $("vis").focus();
    return;
  }
  const reporter = $("reporter").value.trim() || "Patrol";
  sessionStorage.setItem("kohra.patrol.reporter", reporter);
  sessionStorage.setItem("kohra.patrol.stretch", $("stretch").value);
  const report = {
    stretch_id: $("stretch").value,
    visibility_m: vis,
    road: form.road,
    queue_ahead: form.queue,
    source: "patrol",
    reporter,
  };
  const note = $("note").value.trim();
  if (note) report.note = note;
  const btn = e.submitter || document.querySelector("#patrol-form [type=submit]");
  btn.disabled = true;
  try {
    if (demo) {
      lastProposal = demoReport(report, demoNight());
    } else {
      const res = await api.report(report);
      lastProposal = res.proposal;
    }
    renderResult();
    clearInterval(pollTimer);
    pollTimer = setInterval(refreshStatus, demo ? 3000 : 30000);
  } catch (ex) {
    if (ex instanceof AuthRequired) {
      err.textContent = t("sign_in_needed");
      if (await openSignIn()) {
        renderStatic();
        btn.disabled = false;
        return submit(e);
      }
    } else {
      err.textContent = ex.message || String(ex);
    }
  } finally {
    btn.disabled = false;
  }
}

function bind() {
  $("lang").addEventListener("click", toggleLang);
  document.addEventListener("langchange", renderStatic);
  document.querySelectorAll("[data-vis]").forEach((b) =>
    b.addEventListener("click", () => {
      $("vis").value = b.dataset.vis;
      renderStatic();
    })
  );
  $("vis").addEventListener("input", renderStatic);
  document.querySelectorAll("[data-road]").forEach((b) =>
    b.addEventListener("click", () => {
      form.road = b.dataset.road;
      renderStatic();
    })
  );
  $("queue").addEventListener("click", () => {
    form.queue = !form.queue;
    renderStatic();
  });
  $("patrol-form").addEventListener("submit", submit);
  window.addEventListener("storage", (e) => {
    if (demo && DEMO_STORAGE_KEYS.includes(e.key)) refreshStatus();
  });
}

$("reporter").value = sessionStorage.getItem("kohra.patrol.reporter") || "";
bind();
renderStatic();
