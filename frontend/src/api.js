// Every backend call lives here. Success returns the JSON body;
// failure returns { error, detail } (the backend's error shape, or "network").
export const BASE_URL = "http://localhost:8000";

const UNREACHABLE = {
  error: "network",
  detail: "Can't reach the backend at localhost:8000. Is it running?",
};

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${BASE_URL}/api${path}`, options);
  } catch {
    return UNREACHABLE;
  }
  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (res.ok && body) return body;
  if (body && body.error) return { error: body.error, detail: body.detail || "Something went wrong." };
  return { error: "http_" + res.status, detail: `The backend answered with error ${res.status}.` };
}

export const getHealth = () => request("/health");

export const createCheck = () => request("/checks", { method: "POST" });

export function uploadPacks(checkId, files) {
  const form = new FormData();
  files.forEach((f) => form.append("images", f));
  return request(`/checks/${checkId}/packs`, { method: "POST", body: form });
}

export const getCheck = (checkId) => request(`/checks/${checkId}`);

export const getAlerts = () => request("/alerts");

export function uploadPrescription(checkId, file) {
  const form = new FormData();
  form.append("image", file);
  return request(`/checks/${checkId}/prescription`, { method: "POST", body: form });
}

// lines: [{ id, drug_text, strength, frequency_raw, duration_raw }], every line of the check once.
export const confirmPrescription = (checkId, lines) =>
  request(`/checks/${checkId}/prescription`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lines }),
  });

export const compareCheck = (checkId) => request(`/checks/${checkId}/compare`, { method: "POST" });

// ---- DRAP discovery and human review ----
const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// "Check DRAP now": the backend reads dra.gov.pk and saves new notices as pending. Approves nothing.
export const runDrapDiscovery = ({ pages = 1 } = {}) =>
  request(`/drap/discover?pages=${pages}`, { method: "POST" });

// { discoveries, counts, last_run }. status / kind: comma-separated filters.
export function getDiscoveries({ status, kind } = {}) {
  const q = new URLSearchParams();
  if (status) q.set("status", status);
  if (kind) q.set("kind", kind);
  const qs = q.toString();
  return request(`/drap/discoveries${qs ? "?" + qs : ""}`);
}

export const getDiscovery = (id) => request(`/drap/discoveries/${id}`);

// products: [{ product_name, generic_name, manufacturer, classification, reason, batch_nos: [], include }]
export const saveDiscoveryDraft = (id, products, note) =>
  request(`/drap/discoveries/${id}/draft`, json("PUT", { products, note }));

export const approveDiscovery = (id, products, sourceChecked, note) =>
  request(`/drap/discoveries/${id}/approve`, json("POST", { products, source_checked: sourceChecked, note }));

export const rejectDiscovery = (id, reason) => request(`/drap/discoveries/${id}/reject`, json("POST", { reason }));

export const deferDiscovery = (id, note) => request(`/drap/discoveries/${id}/defer`, json("POST", { note }));

export const deleteAlert = (id) => request(`/alerts/${id}`, { method: "DELETE" });

// alerts: [{ alert_no, product_name, classification, reason, source_url, verified_on, batch_nos, ... }]
export const importAlerts = (alerts) =>
  request("/alerts/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ alerts }),
  });

export const addAlert = (alert) =>
  request("/alerts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(alert),
  });
// POST /speak: { blob } (audio/wav) on success, { error: "tts_unavailable", ... } on 501, or { error, detail }.
export async function speakCheck(checkId) {
  let res;
  try {
    res = await fetch(`${BASE_URL}/api/checks/${checkId}/speak`, { method: "POST" });
  } catch {
    return UNREACHABLE;
  }
  if (res.ok) return { blob: await res.blob() };
  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (res.status === 501) return { error: "tts_unavailable", detail: body?.detail, text: body?.text };
  return { error: body?.error || "http_" + res.status, detail: body?.detail || "Something went wrong." };
}

// ---- Chat assistant (stateless: the browser keeps the history) ----
// history: the last messages [{ role: "user" | "bot", text }], so follow-up questions keep their meaning.
export const chatAsk = ({ sessionId, checkId, message, lang, history = [] }) =>
  request("/assistant/chat", json("POST", { session_id: sessionId, check_id: checkId ?? null, message, lang, history }));

// One message: a pack photo plus optional text. The photo always starts a new pack-only check.
export function chatPhoto({ sessionId, checkId, file, lang, message = "", history = [] }) {
  const form = new FormData();
  form.append("session_id", sessionId);
  if (checkId != null) form.append("check_id", String(checkId));
  form.append("lang", lang);
  if (message) form.append("message", message);
  if (history.length) form.append("history", JSON.stringify(history));
  form.append("image", file);
  return request("/assistant/chat", { method: "POST", body: form });
}
