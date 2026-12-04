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

// Reads DRAP's official recall RSS feed (through the backend) and lists notices not saved yet. Writes nothing.
export const getDrapUpdates = () => request("/alerts/drap-updates");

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
