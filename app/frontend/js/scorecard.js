// Scorecard: season totals per run and every night, misses included.
import { startInDemo } from "./settings.js";
import { t, applyI18n, toggleLang, getLang } from "./i18n.js";
import { esc, istDateTime, nightLabel, fmtNum, RUN_ORDER } from "./util.js";
import { api } from "./api.js";
import { loadScorecard } from "./demo.js";

const $ = (id) => document.getElementById(id);
const demo = startInDemo();
let data = null;
let sample = false;
let error = "";

function n(v) {
  return typeof v === "number" ? String(v) : "–";
}

function render() {
  applyI18n();
  $("mode-badge").textContent = demo ? t("mode_demo") : t("mode_live");
  $("mode-badge").className = `badge ${demo ? "badge-demo" : "badge-live"}`;
  $("sample-banner").hidden = !sample;
  const totalsBox = $("totals");
  totalsBox.setAttribute("aria-busy", "false");
  if (error) {
    totalsBox.innerHTML = `<p class="form-error" role="alert">${esc(t("load_failed", { msg: error }))}</p>`;
    return;
  }
  if (!data) return;
  $("season").textContent = data.season ? data.season : "";
  $("updated").textContent = data.updated_at ? t("updated", { time: istDateTime(data.updated_at) }) : "";
  const totals = data.totals || {};
  const runs = RUN_ORDER.filter((r) => totals[r] && Object.keys(totals[r]).length);
  totalsBox.innerHTML = `<div class="table-wrap"><table class="score-table">
    <caption class="visually-hidden">${esc(t("score_title"))}</caption>
    <thead><tr>
      <th scope="col">${esc(t("score_run"))}</th>
      <th scope="col" class="num">${esc(t("score_hits"))}</th><th scope="col" class="num">${esc(t("score_misses"))}</th>
      <th scope="col" class="num">${esc(t("score_fa"))}</th><th scope="col" class="num">${esc(t("score_cn"))}</th>
      <th scope="col" class="num"><abbr title="${esc(t("score_pod_t"))}">${esc(t("score_pod"))}</abbr></th>
      <th scope="col" class="num"><abbr title="${esc(t("score_far_t"))}">${esc(t("score_far"))}</abbr></th>
      <th scope="col" class="num"><abbr title="${esc(t("score_csi_t"))}">${esc(t("score_csi"))}</abbr></th>
    </tr></thead>
    <tbody>${runs
      .map((r) => {
        const x = totals[r];
        return `<tr><th scope="row">${esc(t("run_" + r))}</th>
          <td class="num">${n(x.hits)}</td><td class="num">${n(x.misses)}</td><td class="num">${n(x.false_alarms)}</td>
          <td class="num">${n(x.correct_negatives)}</td><td class="num">${fmtNum(x.pod)}</td>
          <td class="num">${fmtNum(x.far)}</td><td class="num">${fmtNum(x.csi)}</td></tr>`;
      })
      .join("")}</tbody></table></div>
    <p class="small muted">${esc(t("score_pod_t"))} · ${esc(t("score_far_t"))} · ${esc(t("score_csi_t"))}</p>`;

  const nights = [...(data.nights || [])].sort((a, b) => (a.night < b.night ? 1 : -1));
  $("nights").innerHTML = `<div class="table-wrap"><table class="score-table">
    <thead><tr>
      <th scope="col">${esc(t("score_night"))}</th><th scope="col">${esc(t("score_station"))}</th>
      <th scope="col" class="num">${esc(t("score_minvis"))}</th><th scope="col">${esc(t("score_dense"))}</th>
      ${RUN_ORDER.map((r) => `<th scope="col">${esc(t("run_" + r))}</th>`).join("")}
      <th scope="col">${esc(t("score_outcome"))}</th>
    </tr></thead>
    <tbody>${nights
      .map(
        (x) => `<tr>
        <th scope="row">${esc(nightLabel(x.night, getLang()))}</th>
        <td>${esc(x.station || "–")}</td>
        <td class="num">${typeof x.observed_min_vis_m === "number" ? `${x.observed_min_vis_m} m` : "–"}</td>
        <td>${x.dense === true ? esc(t("yes")) : x.dense === false ? esc(t("no")) : "–"}</td>
        ${RUN_ORDER.map((r) => {
          const lvl = (x.levels || {})[r];
          return `<td>${lvl ? `<span class="lvl-text-${esc(lvl)}">${esc(t("level_" + lvl))}</span>` : "–"}</td>`;
        }).join("")}
        <td>${x.outcome_0000 ? `<span class="outcome outcome-${esc(x.outcome_0000)}">${esc(t("outcome_" + x.outcome_0000))}</span>` : "–"}</td>
      </tr>`
      )
      .join("")}</tbody></table></div>`;
}

async function load() {
  try {
    if (demo) {
      const r = await loadScorecard();
      data = r.scorecard;
      sample = r.sample;
    } else {
      data = await api.scorecard();
      sample = false;
    }
    error = "";
  } catch (err) {
    error = err.message || String(err);
  }
  render();
}

$("lang").addEventListener("click", toggleLang);
document.addEventListener("langchange", render);
render();
load();
