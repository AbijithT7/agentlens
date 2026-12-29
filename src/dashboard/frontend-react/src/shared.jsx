import { useEffect, useState } from "react";

export const providers = { mock: "Mock (Offline)", gemini: "Google Gemini", groq: "Groq" };
export const pipelines = { react: "ReAct", rag: "RAG + Tool" };

export function source(id) {
  if (["run-baseline-v1", "run-multimodal-v2"].includes(id)) return "Preloaded demo";
  const provider = /^custom-(react|rag)-(mock|gemini|groq|ollama)$/.exec(id)?.[2];
  if (provider === "mock" || id.startsWith("demo-mock-")) return "Runtime mock";
  return provider ? (providers[provider] || "Ollama") + " API" : "Unclassified";
}

export function title(id) {
  if (id.startsWith("demo-mock-")) return "Offline demo · " + id.slice(-8);
  const [, pipeline] = /^custom-(react|rag)-/.exec(id) || [];
  return pipelines[pipeline] || ({"run-baseline-v1":"Baseline", "run-multimodal-v2":"Multimodal"})[id] || id;
}

export const ms = value => value == null ? "Unavailable" : Number(value.toFixed(3)) + " ms";

export function Status({ value }) {
  const label = { OK: "Success", ERROR: "Failed" }[value] || value;
  return <span className={"status " + value}>{label}</span>;
}

// Ignore late responses after a different run, trace or comparison is selected.
export function useData(fetcher, ...args) {
  const [revision, retry] = useState(0);
  const key = JSON.stringify([revision, ...args]);
  const [state, set] = useState({});
  useEffect(() => {
    let active = true;
    fetcher(...args).then(data => {
      if (active) set({ key, data });
    }).catch(error => {
      if (active) set({ key, error });
    });
    return () => { active = false; };
  }, [key, fetcher]);
  if (state.key !== key) return { message: <p role="status">Loading…</p> };
  if (state.error) return { error: state.error, message: <p role="alert">{state.error.message} <button onClick={() => retry(revision + 1)}>Retry</button></p> };
  return state;
}

