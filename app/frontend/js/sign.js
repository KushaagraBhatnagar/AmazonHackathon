// Variable message sign preview: dark face, amber LED text, three chunks (Hazard / Location / Action).
import { esc } from "./util.js";
import { t } from "./i18n.js";

function face(lines, langCode, label) {
  return `
    <figure class="vms" lang="${langCode}">
      <div class="vms-face" role="img" aria-label="${esc(label)}: ${esc(lines.join(". "))}">
        ${lines.map((l, i) => `<div class="vms-line vms-l${i}">${esc(l)}</div>`).join("")}
      </div>
      <figcaption>${esc(label)}</figcaption>
    </figure>`;
}

/** HTML for the Hindi and English faces of a sign object (CONTRACT.md fields *_en / *_hi). */
export function signHtml(sign, opts = {}) {
  if (!sign) return "";
  const hi = [sign.hazard_hi, sign.location_hi, sign.action_hi].filter(Boolean);
  const en = [sign.hazard_en, sign.location_en, sign.action_en].filter(Boolean);
  const source =
    sign.generated_by && !opts.hideSource
      ? `<p class="small muted">${sign.generated_by === "bedrock" ? "Wording: Bedrock (numbers from rules, checked)" : "Wording: template"}</p>`
      : "";
  return `<div class="vms-pair">${hi.length ? face(hi, "hi", t("sign_hi")) : ""}${face(en, "en", t("sign_en"))}</div>${source}`;
}
