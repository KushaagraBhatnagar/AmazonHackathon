// Inline SVG corridor diagram, km 0 to 165, stretches coloured by level (with text labels too).
import { STRETCHES, CORRIDOR_KM } from "./stretches.js";
import { t, pick } from "./i18n.js";
import { esc, fmtP } from "./util.js";

const W = 1000;
const X0 = 20;
const X1 = 980;
const x = (km) => X0 + ((X1 - X0) * km) / CORRIDOR_KM;

/**
 * @param {Object<string,{level:string,p:number}>} byId current level per stretch id
 * @param {string} selected selected stretch id
 * @param {{stretch_id:string,mode:string}[]} markers live proposals to mark on the road
 */
export function corridorSvg(byId, selected, markers = []) {
  const parts = [];
  for (const s of STRETCHES) {
    const cur = byId[s.id] || {};
    const level = cur.level || "NONE";
    const x0 = x(s.km_from) + 2;
    const x1 = x(s.km_to) - 2;
    const mid = (x0 + x1) / 2;
    const sel = s.id === selected;
    parts.push(`
      <g class="cor-seg ${sel ? "is-selected" : ""}" data-stretch="${s.id}" tabindex="-1">
        <title>${esc(pick(s, "name"))}: ${esc(t("level_" + level))}${typeof cur.p === "number" ? ` (${esc(fmtP(cur.p))})` : ""}</title>
        <rect x="${x0}" y="44" width="${x1 - x0}" height="36" class="lvl-fill-${level}"/>
        ${sel ? `<rect x="${x0 - 3}" y="41" width="${x1 - x0 + 6}" height="42" class="cor-sel"/>` : ""}
        <text x="${mid}" y="24" class="cor-name" text-anchor="middle">${esc(pick(s, "name"))}</text>
        <text x="${mid}" y="67" class="cor-lvl lvl-text-${level}" text-anchor="middle">${esc(t("level_" + level))}</text>
      </g>`);
  }
  for (const km of [0, 35, 70, 110, 140, 165]) {
    parts.push(`<line x1="${x(km)}" y1="84" x2="${x(km)}" y2="92" class="cor-tick"/>`);
    parts.push(`<text x="${x(km)}" y="108" class="cor-km" text-anchor="${km === 0 ? "start" : km === CORRIDOR_KM ? "end" : "middle"}">km ${km}</text>`);
  }
  // Live report markers: a pointer below the road, clear of the level text.
  for (const m of markers) {
    const s = STRETCHES.find((z) => z.id === m.stretch_id);
    if (!s) continue;
    const km = m.km ?? (s.km_from + s.km_to) / 2;
    parts.push(`<g class="cor-marker"><title>${esc(m.label || m.mode)}</title>
      <path d="M ${x(km)} 86 l -8 11 h 16 z" class="cor-marker-shape"/>
      <text x="${x(km)}" y="111" class="cor-marker-text" text-anchor="middle">${esc(t("report_marker"))}</text></g>`);
  }
  return `<svg viewBox="0 0 ${W} 116" class="corridor-svg" role="img" aria-labelledby="cor-title cor-desc" preserveAspectRatio="xMidYMid meet">
    <title id="cor-title">${esc(t("corridor_title"))}</title>
    <desc id="cor-desc">${STRETCHES.map((s) => `${pick(s, "name")} km ${s.km_from}-${s.km_to}: ${t("level_" + ((byId[s.id] || {}).level || "NONE"))}`).join("; ")}</desc>
    ${parts.join("")}
  </svg>`;
}
