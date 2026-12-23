import { SERVER_DOWN, friendlyMessage } from "./errors";

const BASE = import.meta.env.VITE_API_URL || "";
const TOKEN_KEY = "token";

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

export async function api(path, { method = "GET", body, form } = {}) {
  const token = getToken();
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers: {
        // For file uploads the browser sets the multipart Content-Type itself.
        ...(form ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
    });
  } catch {
    throw new ApiError(0, SERVER_DOWN); // network failure: nothing answered
  }
  const text = await res.text();
  let json = null;
  try { json = text ? JSON.parse(text) : null; } catch { /* plain-text error page */ }
  if (!res.ok) {
    const msg = friendlyMessage(res.status, json, res.statusText);
    // A rejected token (not a failed login) means the session ended: go back to sign-in.
    if (res.status === 401 && token && !path.startsWith("/api/auth/")) {
      clearToken();
      window.dispatchEvent(new Event("session-ended"));
    }
    throw new ApiError(res.status, msg);
  }
  return json;
}

export async function login(username, password) {
  const data = await api("/api/auth/login", { method: "POST", body: { username, password } });
  setToken(data.token);
  return data.user;
}

// Fetch an image the server only shows to signed-in people; returns a URL for <img src>.
export async function imageUrl(path) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, { headers: { Authorization: `Bearer ${getToken()}` } });
  } catch {
    throw new ApiError(0, SERVER_DOWN);
  }
  if (!res.ok) throw new ApiError(res.status, friendlyMessage(res.status, null, res.statusText));
  return URL.createObjectURL(await res.blob());
}
