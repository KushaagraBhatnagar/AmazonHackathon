// Reads window.KOHRA_CONFIG (config.js written at deploy time, else config.example.js).
const raw = window.KOHRA_CONFIG || {};

export const config = {
  apiUrl: String(raw.apiUrl || "").replace(/\/+$/, ""),
  region: raw.region || "ap-south-1",
  userPoolClientId: raw.userPoolClientId || "",
  demo: raw.demo !== false,
};

/** Live mode needs an API URL and demo switched off. Adding ?demo=1 to the URL forces replay mode. */
export function liveAvailable() {
  return !!config.apiUrl && !config.demo;
}

export function forcedDemo() {
  return new URLSearchParams(location.search).get("demo") === "1";
}

export function startInDemo() {
  return !liveAvailable() || forcedDemo();
}
