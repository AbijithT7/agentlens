import { ms, Status } from "../shared";

export default function TracesExplorer({ traces, selected, onSelect }) {
  if (!traces.length) return <p>No traces for this run.</p>;
  return <div className="traceList">{traces.map(t =>
    <button key={t.trace_id} aria-pressed={t.trace_id === selected} onClick={() => onSelect(t.trace_id)}>
      <span className="row"><b>{t.root_name}</b><Status value={t.status}/></span>
      <small>{new Date(t.created_at).toLocaleString()} · {ms(t.duration_ms)}</small>
      <code>{t.trace_id}</code>
    </button>)}</div>;
}
