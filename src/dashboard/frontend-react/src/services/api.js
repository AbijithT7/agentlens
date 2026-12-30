const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function requestJson(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  const data = await res.json().catch(() => null);
  if (!data) throw new Error("No JSON response. Check the FastAPI connection.");
  if (!res.ok) {
    const msg = data.detail || data.error || res.statusText || `HTTP ${res.status}`;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

export function fetchHealth() {
  return requestJson("/api/health");
}

export function fetchRuns() {
  return requestJson("/api/runs");
}

export function deleteRun(runId) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}`, {
    method: "DELETE",
  });
}

export function deleteRuns({ runIds = [], deleteAll = false } = {}) {
  return requestJson("/api/runs/delete", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_ids: runIds, delete_all: deleteAll }),
  });
}

export function fetchTracesForRun(runId) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}/traces`);
}

export function fetchTraceDetail(traceId) {
  return requestJson(`/api/traces/${encodeURIComponent(traceId)}`);
}

export function runDemoPipeline(pipeline) {
  return requestJson("/api/demo/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pipeline, run_id: "demo-mock-" + crypto.randomUUID() }),
  });
}

export function runCustomPrompt({ prompt, pipeline, provider }) {
  return requestJson("/api/run_custom", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, pipeline, provider }),
  });
}

export function fetchEvalAnalytics() {
  return requestJson("/api/analytics/eval");
}

export function fetchRunComparison(runA, runB) {
  const params = new URLSearchParams();
  if (runA) params.set("run_a", runA);
  if (runB) params.set("run_b", runB);
  const qs = params.toString();
  return requestJson(`/api/analytics/compare${qs ? `?${qs}` : ""}`);
}

