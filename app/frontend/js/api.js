// HTTP API client (CONTRACT.md section 7). Read routes are public; write routes send the Cognito ID token.
import { config } from "./settings.js";
import { idToken } from "./auth.js";

export class AuthRequired extends Error {}

async function call(method, path, body, needsAuth = false) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (needsAuth) {
    const token = await idToken();
    if (!token) throw new AuthRequired("Sign in first");
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${config.apiUrl}/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 || res.status === 403) throw new AuthRequired(`HTTP ${res.status}`);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || data.error || `HTTP ${res.status}`);
  return data;
}

export const api = {
  health: () => call("GET", "/health"),
  plan: (night) => call("GET", `/plan${night ? `?night=${encodeURIComponent(night)}` : ""}`),
  proposals: (status = "PENDING") => call("GET", `/proposals?status=${encodeURIComponent(status)}`),
  allProposals: () => call("GET", "/proposals"),
  audit: (night) => call("GET", `/audit${night ? `?night=${encodeURIComponent(night)}` : ""}`),
  scorecard: () => call("GET", "/scorecard"),
  report: (report) => call("POST", "/reports", report, true),
  decide: (id, decision) => call("POST", `/proposals/${encodeURIComponent(id)}/decision`, decision, true),
};
