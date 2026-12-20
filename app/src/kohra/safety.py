"""Safe speed from reported visibility (stopping sight distance) and bilingual sign drafts.

SSD (m) = 0.278 * V * t + V^2 / (254 * f), V in km/h, t = 2.5 s perception-reaction time,
f = 0.35 dry road, 0.25 wet road / heavy fog moisture.
The safe speed is the highest V whose SSD fits inside the reported visibility,
rounded down to 10 km/h and capped at the expressway limits. Officers always approve or change it.
"""
import math

REACTION_S = 2.5
FRICTION = {"dry": 0.35, "wet": 0.25}
LIMITS = {"light": 100, "heavy": 80}
MIN_ADVISED = 20


def ssd(v_kmh, surface="dry"):
    f = FRICTION.get(surface, 0.35)
    return 0.278 * v_kmh * REACTION_S + v_kmh ** 2 / (254 * f)


def safe_speed(visibility_m, surface="dry"):
    f = FRICTION.get(surface, 0.35)
    a = 1 / (254 * f)
    b = 0.278 * REACTION_S
    v = (-b + math.sqrt(b * b + 4 * a * max(visibility_m, 0))) / (2 * a)
    v10 = int(v // 10 * 10)
    return {
        "raw_kmh": round(v, 1),
        "light_kmh": min(v10, LIMITS["light"]),
        "heavy_kmh": min(v10, LIMITS["heavy"]),
        "convoy": v10 < MIN_ADVISED,
        "ssd_at_light_m": round(ssd(min(v10, LIMITS["light"]), surface)),
    }


def sign_text(visibility_m, speed):
    if speed["convoy"]:
        return {
            "en": f"DENSE FOG – VISIBILITY {int(visibility_m)} m – FOLLOW PATROL CONVOY – HAZARD LIGHTS ON",
            "hi": f"घना कोहरा – दृश्यता {int(visibility_m)} मीटर – पेट्रोल काफ़िले के पीछे चलें – हैज़र्ड लाइट जलाएं",
        }
    return {
        "en": f"FOG AHEAD – MAX {speed['light_kmh']} km/h (HEAVY {speed['heavy_kmh']}) – LOW BEAM – KEEP DISTANCE",
        "hi": f"आगे कोहरा – अधिकतम {speed['light_kmh']} किमी/घंटा (भारी वाहन {speed['heavy_kmh']}) – लो बीम – दूरी बनाए रखें",
    }


def plan_actions(level, stretch):
    if level == "LIKELY":
        return [f"Pre-position patrol at {stretch['patrol']} by 23:00",
                "Keep fog signs ready with the drafts below; set speed only from live visibility reports",
                "Check cameras every 30 min from 00:00"]
    if level == "WATCH":
        return [f"Patrol at {stretch['patrol']} on standby from 02:00",
                "Check cameras hourly from 00:00"]
    return ["Normal operations"]
