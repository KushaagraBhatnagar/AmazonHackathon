// Cognito sign-in with plain fetch (no SDK). Tokens are kept in sessionStorage for this tab only.
import { config } from "./settings.js";

const KEY = "kohra.tokens";

function endpoint() {
  return `https://cognito-idp.${config.region}.amazonaws.com/`;
}

async function cognito(target, body) {
  const res = await fetch(endpoint(), {
    method: "POST",
    headers: {
      "Content-Type": "application/x-amz-json-1.1",
      "X-Amz-Target": `AWSCognitoIdentityProviderService.${target}`,
    },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.message || data.__type || `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data;
}

function decodeJwt(token) {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const json = decodeURIComponent(
      atob(part)
        .split("")
        .map((c) => "%" + c.charCodeAt(0).toString(16).padStart(2, "0"))
        .join("")
    );
    return JSON.parse(json);
  } catch {
    return {};
  }
}

function store(result) {
  const tokens = {
    idToken: result.IdToken,
    accessToken: result.AccessToken,
    refreshToken: result.RefreshToken,
    expiresAt: Date.now() + (result.ExpiresIn || 3600) * 1000,
  };
  sessionStorage.setItem(KEY, JSON.stringify(tokens));
  return tokens;
}

export function getTokens() {
  try {
    const t = JSON.parse(sessionStorage.getItem(KEY) || "null");
    if (t && t.idToken && t.expiresAt > Date.now() + 30000) return t;
  } catch {
    /* ignore */
  }
  return null;
}

export function currentUser() {
  const t = getTokens();
  if (!t) return null;
  const claims = decodeJwt(t.idToken);
  return claims.name || claims.email || claims["cognito:username"] || "officer";
}

export function signOut() {
  sessionStorage.removeItem(KEY);
}

/**
 * Sign in. Returns {ok: true} or {challenge: "NEW_PASSWORD_REQUIRED", session, username}.
 */
export async function signIn(username, password) {
  if (!config.userPoolClientId) throw new Error("userPoolClientId is not configured");
  const data = await cognito("InitiateAuth", {
    AuthFlow: "USER_PASSWORD_AUTH",
    ClientId: config.userPoolClientId,
    AuthParameters: { USERNAME: username, PASSWORD: password },
  });
  if (data.ChallengeName === "NEW_PASSWORD_REQUIRED") {
    return { challenge: "NEW_PASSWORD_REQUIRED", session: data.Session, username };
  }
  if (data.ChallengeName) throw new Error(`Unsupported sign-in step: ${data.ChallengeName}`);
  store(data.AuthenticationResult);
  return { ok: true };
}

export async function completeNewPassword(username, newPassword, session) {
  const data = await cognito("RespondToAuthChallenge", {
    ChallengeName: "NEW_PASSWORD_REQUIRED",
    ClientId: config.userPoolClientId,
    Session: session,
    ChallengeResponses: { USERNAME: username, NEW_PASSWORD: newPassword },
  });
  if (!data.AuthenticationResult) throw new Error("Password change did not complete");
  store(data.AuthenticationResult);
  return { ok: true };
}

/** Refresh the ID token with the refresh token, if there is one. */
export async function refresh() {
  let t;
  try {
    t = JSON.parse(sessionStorage.getItem(KEY) || "null");
  } catch {
    t = null;
  }
  if (!t || !t.refreshToken) return null;
  const data = await cognito("InitiateAuth", {
    AuthFlow: "REFRESH_TOKEN_AUTH",
    ClientId: config.userPoolClientId,
    AuthParameters: { REFRESH_TOKEN: t.refreshToken },
  });
  const r = data.AuthenticationResult;
  if (!r) return null;
  return store({ ...r, RefreshToken: t.refreshToken });
}

export async function idToken() {
  const t = getTokens();
  if (t) return t.idToken;
  const r = await refresh().catch(() => null);
  return r ? r.idToken : null;
}
