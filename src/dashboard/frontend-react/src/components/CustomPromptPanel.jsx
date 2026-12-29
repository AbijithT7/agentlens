import { useState } from "react";
import { runCustomPrompt, runDemoPipeline } from "../services/api";
import { ms, pipelines, providers, Status } from "../shared";

export default function CustomPromptPanel({ inspect, refresh }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    const { prompt, pipeline, provider, demo } = Object.fromEntries(new FormData(event.currentTarget));
    setResult(null);
    setError("");
    if (!demo && !prompt.trim()) return setError("Enter a prompt to run the agent.");
    setBusy(true);
    try {
      if (demo) {
        const res = await runDemoPipeline(demo);
        setResult({ ...res, provider: "mock", response: res.output, demo });
      } else {
        const res = await runCustomPrompt({ prompt: prompt.trim(), pipeline, provider });
        if (res.provider !== provider || res.execution_mode !== (provider === "mock" ? "mock" : "live_api")) {
          throw new Error("The returned provider or execution mode did not match your selection.");
        }
        setResult(res);
      }
    } catch (err) {
      setError((demo ? "Offline demo" : providers[provider]) + " failed. " + err.message);
    } finally {
      setBusy(false);
      refresh();
    }
  }
  return <div className="runner">
    <form className="panel pad" onSubmit={submit}>
      <label>Prompt<textarea name="prompt" maxLength={4000} required rows="4" placeholder="Check booking BK101" disabled={busy}/></label>
      <div className="controls">
        <label>Pipeline<select name="pipeline" disabled={busy}>{Object.entries(pipelines).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        <label>Provider<select name="provider" disabled={busy}>{Object.entries(providers).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        <button className="primary" disabled={busy}>Run agent</button>
      </div>
    </form>
    <div aria-live="polite">
      {busy && <p>Running pipeline…</p>}
      {error && <p role="alert">{error}</p>}
      {result && <section className="panel pad result">
        <div className="row"><h2>Response</h2><Status value={result.status}/></div>
        {result.error && <p role="alert">{result.error}</p>}
        <div className="answer">{result.response}</div>
        <dl>
          <dt>Provider</dt><dd>{providers[result.provider]} {result.provider !== "mock" && "· Live API"}</dd>
          <dt>Pipeline</dt><dd>{pipelines[result.pipeline] || result.demo}</dd>
          {!result.demo && <>
            <dt>Model</dt><dd>{result.model_name && result.model_name !== result.provider ? result.model_name : "Unavailable"}</dd>
            <dt>Latency</dt><dd>{ms(result.latency_ms)}</dd>
            <dt>Tokens</dt><dd>{result.total_tokens ?? "Unavailable"} {result.input_tokens != null && result.output_tokens != null && `(${result.input_tokens} in / ${result.output_tokens} out)`}</dd>
            {result.cost_usd != null && <><dt>Estimated cost</dt><dd>${result.cost_usd}</dd></>}
            <dt>Trace ID</dt><dd><code>{result.trace_id || "Unavailable"}</code></dd>
          </>}
        </dl>
        {(result.trace_id || result.demo) && <button onClick={() => inspect(result.run_id, result.trace_id)}>Inspect trace →</button>}
      </section>}
    </div>
    <details><summary>Offline demo scenarios</summary>
      <form className="row" onSubmit={submit}>
        <select name="demo" aria-label="Demo pipeline" disabled={busy}>
          <option value="multimodal">Multimodal</option><option value="react">ReAct</option>
          <option value="rag">RAG + Tool</option><option value="failure">Failure scenario</option>
        </select>
        <button disabled={busy}>Run offline demo</button>
      </form>
    </details>
  </div>;
}
