import { ms } from "../shared";

export default function SpanInspector({ span: s }) {
  return <>
    <h3>Span Inspector</h3>
    <dl>
      <dt>Operation</dt><dd>{s.name}</dd>
      <dt>Trace ID</dt><dd><code>{s.trace_id}</code></dd>
      <dt>Span ID</dt><dd><code>{s.span_id}</code></dd>
      <dt>Parent span ID</dt><dd><code>{s.parent_span_id || "None (root)"}</code></dd>
      <dt>Start</dt><dd>{ms(s.start_offset_ms)} from trace start</dd>
      <dt>End</dt><dd>{ms(s.start_offset_ms + s.duration_ms)} from trace start</dd>
      <dt>Duration</dt><dd>{ms(s.duration_ms)}</dd>
      <dt>Tokens</dt><dd>{s.input_tokens || s.output_tokens ? `${s.input_tokens} in / ${s.output_tokens} out` : "Unavailable"}</dd>
      {s.status_code === "ERROR" && <><dt>Error</dt><dd role="alert">{s.status_message || "No message recorded"}</dd></>}
    </dl>
    <details><summary>Details</summary>
      <p>{s.service_name} · Session {s.session_id} · Latency {ms(s.latency_ms)} {s.cost_usd > 0 && "· $" + s.cost_usd}</p>
      <pre>{JSON.stringify(s.attributes, null, 2)}</pre>
    </details>
  </>;
}
