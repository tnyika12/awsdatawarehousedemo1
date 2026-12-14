const region = import.meta.env.VITE_COGNITO_REGION ?? "";
const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID ?? "";
const domain = import.meta.env.VITE_COGNITO_DOMAIN ?? "";
const redirectUri = import.meta.env.VITE_COGNITO_REDIRECT_URI ?? `${window.location.origin}/callback`;

export const authConfigured = Boolean(region && clientId && domain);
export const demoMode = !import.meta.env.VITE_API_URL || import.meta.env.VITE_API_URL === "demo";

const TOKEN_KEY = "nexus.access_token";
const ID_TOKEN_KEY = "nexus.id_token";
const VERIFIER_KEY = "nexus.pkce_verifier";
const STATE_KEY = "nexus.oauth_state";

function base64Url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomString(length = 64): string {
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  return base64Url(bytes).slice(0, length);
}

async function sha256(value: string): Promise<Uint8Array> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return new Uint8Array(digest);
}

export async function login(): Promise<void> {
  if (!authConfigured) return;
  const verifier = randomString(96);
  const state = randomString(24);
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  sessionStorage.setItem(STATE_KEY, state);
  const challenge = base64Url(await sha256(verifier));
  const params = new URLSearchParams({
    client_id: clientId,
    response_type: "code",
    scope: "openid email profile",
    redirect_uri: redirectUri,
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
  window.location.assign(`https://${domain}.auth.${region}.amazoncognito.com/oauth2/authorize?${params.toString()}`);
}

export async function handleCallback(code: string, state: string): Promise<void> {
  const expectedState = sessionStorage.getItem(STATE_KEY);
  if (!expectedState || state !== expectedState) throw new Error("OAuth state did not match.");
  const verifier = sessionStorage.getItem(VERIFIER_KEY);
  if (!verifier) throw new Error("Missing PKCE verifier.");
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    client_id: clientId,
    code,
    redirect_uri: redirectUri,
    code_verifier: verifier,
  });
  const response = await fetch(`https://${domain}.auth.${region}.amazoncognito.com/oauth2/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!response.ok) throw new Error("Token exchange failed.");
  const payload = (await response.json()) as { access_token: string; id_token: string };
  sessionStorage.setItem(TOKEN_KEY, payload.access_token);
  sessionStorage.setItem(ID_TOKEN_KEY, payload.id_token);
  sessionStorage.removeItem(VERIFIER_KEY);
  sessionStorage.removeItem(STATE_KEY);
}

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function decodeIdToken(): { name?: string; email?: string; groups: string[] } | null {
  const token = sessionStorage.getItem(ID_TOKEN_KEY);
  if (!token) return null;
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return {
      name: payload.name ?? payload["cognito:username"] ?? payload.email,
      email: payload.email,
      groups: payload["cognito:groups"] ?? [],
    };
  } catch {
    return null;
  }
}

export function logout(): void {
  sessionStorage.clear();
  if (authConfigured) {
    const params = new URLSearchParams({ client_id: clientId, logout_uri: window.location.origin });
    window.location.assign(`https://${domain}.auth.${region}.amazoncognito.com/logout?${params.toString()}`);
  } else {
    window.location.assign("/");
  }
}
