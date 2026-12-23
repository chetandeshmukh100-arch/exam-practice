// Turn a failed request into a message a parent or child can act on.
export const SERVER_DOWN =
  "Cannot reach the server. Check that the backend is running (see backend/README.md), then try again.";

export function friendlyMessage(status, json, statusText = "") {
  const detail = json?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
  }
  if (typeof detail === "string" && detail) return detail;
  // Gateway-style failures with no message from our API: the proxy cannot reach the backend.
  if (status >= 500) return SERVER_DOWN;
  return statusText || `Request failed (${status})`;
}
