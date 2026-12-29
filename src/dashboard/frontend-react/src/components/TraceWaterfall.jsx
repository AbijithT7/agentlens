import { Fragment, useState } from "react";
import { fetchTraceDetail } from "../services/api";
import { ms, Status, useData } from "../shared";
import SpanInspector from "./SpanInspector";

function operation(span) {
  if (span.name === "chain" && span.span_kind === "agent_step") return "Agent execution";
  if (span.span_kind === "llm") return "LLM call";
  if (span.name === "retriever") return "Document retrieval";
  return span.name.replaceAll("_", " ");
}

const kinds = { agent_step: "Agent", llm: "LLM", tool: "Tool", retrieval: "Retrieval", retriever: "Retrieval" };

export default function TraceWaterfall({ id }) {
  const { data, message } = useData(fetchTraceDetail, id);
  const [selected, select] = useState(null);
  if (message) return message;
  const percent = n => (100 * n / data.total_duration_ms) + "%";
  return <section className="panel">
    <div className="pad">
      <div className="row"><h2>Execution steps</h2><span>{data.span_count} spans · {ms(data.total_duration_ms)}</span></div>
      <small>Trace ID <code>{id}</code></small>
    </div>
    <table className="steps">
      <thead><tr><th>Operation</th><th>Type</th><th>Duration</th><th>Status</th></tr></thead>
      <tbody>{data.spans.map(s => {
        const open = selected === s.span_id;
        return <Fragment key={s.span_id}>
          <tr className={open ? "active" : ""} onClick={() => select(open ? null : s.span_id)}>
            <td><button className="link" aria-expanded={open} title={s.name}>{operation(s)}</button></td>
            <td data-label="Type">{kinds[s.span_kind] || s.span_kind}</td>
            <td data-label="Duration">{ms(s.duration_ms)}
              {data.total_duration_ms > 0 && <div className="track"><div style={{ marginLeft:percent(s.start_offset_ms), width:percent(s.duration_ms) }}/></div>}
            </td>
            <td data-label="Status"><Status value={s.status_code}/></td>
          </tr>
          {open && <tr><td className="inspector" colSpan="4"><SpanInspector span={s}/></td></tr>}
        </Fragment>;
      })}</tbody>
    </table>
  </section>;
}

