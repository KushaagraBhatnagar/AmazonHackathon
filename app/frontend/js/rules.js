// Safe-speed rules, used for the reason line and for simulated proposals in replay mode.
// The same rules run on the server; the server result is always the one that counts in live mode.
//
// Stopping distance (m) = 0.278 * V * t + V^2 / (254 * f)
//   t = 2.5 s reaction time
//   f = 0.35 for a car on a dry road, 0.25 for a wet road or a heavy vehicle
// Below 50 m visibility: stop / convoy, no number on the sign.

import { STRETCHES, stretchById } from "./stretches.js";

export const REACTION_S = 2.5;
export const F_DRY = 0.35;
export const F_WET_OR_HEAVY = 0.25;
export const CAP_CAR = 60;
export const CAP_HEAVY = 40;
export const STOP_BELOW_M = 50;
export const STEP_KMH = 20;

export function stoppingDistance(speedKmh, f) {
  return 0.278 * speedKmh * REACTION_S + (speedKmh * speedKmh) / (254 * f);
}

/** Highest speed (km/h, rounded down to 5) whose stopping distance fits inside the visibility. */
export function safeSpeed(visibilityM, f) {
  const a = 1 / (254 * f);
  const b = 0.278 * REACTION_S;
  const v = (-b + Math.sqrt(b * b + 4 * a * visibilityM)) / (2 * a);
  return Math.max(0, Math.floor(v / 5) * 5);
}

export function frictionFor(road, heavy) {
  return heavy || road === "wet" ? F_WET_OR_HEAVY : F_DRY;
}

/** Car and heavy-vehicle speeds for a visibility, capped at the seasonal caps. Null below 50 m. */
export function speedsFor(visibilityM, road = "dry") {
  if (visibilityM < STOP_BELOW_M) return { speed_car: null, speed_heavy: null };
  return {
    speed_car: Math.min(CAP_CAR, safeSpeed(visibilityM, frictionFor(road, false))),
    speed_heavy: Math.min(CAP_HEAVY, safeSpeed(visibilityM, frictionFor(road, true))),
  };
}

/** Numbers for the reason line: stopping distance at the proposed speed and at the cap. */
export function reasonFor(speedCar, visibilityM, road = "dry") {
  const f = frictionFor(road, false);
  return {
    stop_dist_at_speed_m: speedCar ? Math.round(stoppingDistance(speedCar, f)) : null,
    stop_dist_at_cap_m: Math.round(stoppingDistance(CAP_CAR, f)),
    visibility_m: visibilityM,
  };
}

function upper(s) {
  return String(s).toUpperCase();
}

export function signFor(mode, stretch, speedCar) {
  const loc_en = `${upper(stretch.name)} KM ${stretch.km_from}-${stretch.km_to}`;
  const loc_hi = `${stretch.name_hi} किमी ${stretch.km_from}-${stretch.km_to}`;
  if (mode === "QUEUE_WARNING") {
    return {
      hazard_en: "STOPPED TRAFFIC IN FOG AHEAD", location_en: loc_en, action_en: "STOP/CONVOY",
      hazard_hi: "आगे कोहरे में रुका यातायात", location_hi: loc_hi, action_hi: "रुकें/काफिले में चलें",
      generated_by: "template",
    };
  }
  if (mode === "STOP_CONVOY") {
    return {
      hazard_en: "DENSE FOG", location_en: loc_en, action_en: "STOP/CONVOY",
      hazard_hi: "घना कोहरा", location_hi: loc_hi, action_hi: "रुकें/काफिले में चलें",
      generated_by: "template",
    };
  }
  if (mode === "SENSOR_CHECK") {
    return {
      hazard_en: "FOG", location_en: loc_en, action_en: "DRIVE WITH CARE",
      hazard_hi: "कोहरा", location_hi: loc_hi, action_hi: "सावधानी से चलें",
      generated_by: "template",
    };
  }
  return {
    hazard_en: "DENSE FOG", location_en: loc_en, action_en: `${speedCar} KM/H`,
    hazard_hi: "घना कोहरा", location_hi: loc_hi, action_hi: `${speedCar} किमी/घं`,
    generated_by: "template",
  };
}

/**
 * Step-down plan for the stretches next to the reported one: speeds may rise by at most 20 km/h per
 * stretch moving away, until they reach the seasonal cap. Immediate neighbours always get the
 * "FOG AHEAD - SLOW DOWN" message.
 */
export function stepDownFor(stretchId, speedCar, speedHeavy) {
  const idx = STRETCHES.findIndex((s) => s.id === stretchId);
  const out = [];
  for (const dir of [-1, 1]) {
    let car = speedCar ?? 0;
    let heavy = speedHeavy ?? 0;
    for (let i = idx + dir, n = 1; i >= 0 && i < STRETCHES.length; i += dir, n++) {
      const nextCar = Math.min(CAP_CAR, car + STEP_KMH);
      const nextHeavy = Math.min(CAP_HEAVY, heavy + STEP_KMH);
      const atCap = nextCar >= CAP_CAR && nextHeavy >= CAP_HEAVY;
      if (n > 1 && car >= CAP_CAR && heavy >= CAP_HEAVY) break;
      out.push({
        stretch_id: STRETCHES[i].id,
        speed_car: nextCar,
        speed_heavy: nextHeavy,
        text_en: "FOG AHEAD - SLOW DOWN",
        text_hi: "आगे कोहरा - धीमे चलें",
      });
      car = nextCar;
      heavy = nextHeavy;
      if (atCap) break;
    }
  }
  return out.sort(
    (a, b) => STRETCHES.findIndex((s) => s.id === a.stretch_id) - STRETCHES.findIndex((s) => s.id === b.stretch_id)
  );
}

/** Build a proposal locally (replay mode only). Mirrors the server rules in CONTRACT.md section 7. */
export function buildProposal(report) {
  const stretch = stretchById(report.stretch_id);
  const vis = Number(report.visibility_m);
  let mode = "SPEED";
  let sensorFault = false;
  if (report.source === "camera" && vis === 0) {
    mode = "SENSOR_CHECK";
    sensorFault = true;
  } else if (report.queue_ahead) {
    mode = "QUEUE_WARNING";
  } else if (vis < STOP_BELOW_M) {
    mode = "STOP_CONVOY";
  }
  // Sensor check: no change until a patrol confirms. Queue warning: the sign says STOP/CONVOY, no number.
  const sp =
    mode === "SENSOR_CHECK" || mode === "QUEUE_WARNING" ? { speed_car: null, speed_heavy: null } : speedsFor(vis, report.road);
  const now = new Date().toISOString();
  return {
    proposal_id: `sim-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
    created_at: now,
    stretch_id: stretch.id,
    visibility_m: vis,
    road: report.road,
    queue_ahead: !!report.queue_ahead,
    source: report.source || "patrol",
    reporter: report.reporter || "Patrol",
    note: report.note || null,
    mode,
    sensor_fault: sensorFault,
    speed_car: sp.speed_car,
    speed_heavy: sp.speed_heavy,
    seasonal_cap_car: CAP_CAR,
    seasonal_cap_heavy: CAP_HEAVY,
    reason: reasonFor(sp.speed_car, vis, report.road),
    step_down: mode === "SENSOR_CHECK" ? [] : stepDownFor(stretch.id, sp.speed_car, sp.speed_heavy),
    sign: signFor(mode, stretch, sp.speed_car),
    audio_url: null,
    status: "PENDING",
    decided_by: null,
    decided_at: null,
    decision_note: null,
    simulated: true,
  };
}
