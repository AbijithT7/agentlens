import { useState } from "react";
import { source, title, Status } from "../shared";

export default function OverviewStats({ runs, inspect }) {
  const [filter, setFilter] = useState("");
  const visible = runs.filter(r => !filter || source(r.run_id) === filter);
  const sum = field => visible.reduce((n, run) => n + run[field], 0);
  const stats = [
    ["Total Runs", visible.length, "M5 4l15 8-15 8z"],
    ["Total Traces", sum("trace_count"), "M5 4v14h5M5 8h6M11 5h9v6h-9zM10 15h8v6h-8z"],
    ["Total Spans", sum("span_count"), "M3 5h11M7 12h14M4 19h6"],
    ["Failed Runs", visible.filter(r => r.status === "ERROR").length, "M12 3L2 20h20zM12 9v4m0 3v.5"]
  ];
  return <>
    <section className="stats">{stats.map(([label, value, path]) =>
      <div className="panel metric" key={label}>
        <div className="row">{label}<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg></div>
        <strong>{value.toLocaleString()}</strong>
      </div>)}</section>
    <section className="panel">
      <div className="row pad"><h2>Recent runs</h2>
        <select aria-label="Filter overview by source" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="">All sources</option>
          {[...new Set(runs.map(r => source(r.run_id)))].map(s => <option key={s}>{s}</option>)}
        </select>
      </div>
      <table><thead><tr>{["Run", "Source", "Traces", "Spans", "Status", "Last activity"].map(label => <th key={label}>{label}</th>)}</tr></thead>
        <tbody>{visible.slice(0, 6).map(r =>
          <tr key={r.run_id} onClick={() => inspect(r.run_id)}>
            <td><button className="link">{title(r.run_id)}</button></td>
            <td data-label="Source">{source(r.run_id)}</td>
            <td data-label="Traces">{r.trace_count}</td>
            <td data-label="Spans">{r.span_count}</td>
            <td data-label="Status"><Status value={r.status}/></td>
            <td data-label="Last activity">{r.latest_at ? new Date(r.latest_at).toLocaleString(undefined, {dateStyle:"medium", timeStyle:"short"}) : "Unavailable"}</td>
          </tr>)}</tbody>
      </table>
      {!runs.length && <p>No runs recorded yet.</p>}
      <div className="row pad foot"><span>Totals reflect the selected source. Repeated executions with the same run ID are grouped.</span><a href="#traces">View all traces →</a></div>
    </section>
  </>;
}

