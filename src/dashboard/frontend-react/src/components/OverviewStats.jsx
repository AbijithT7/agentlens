import { useState } from "react";
import { deleteRun, deleteRuns } from "../services/api";
import { source, title, Status } from "../shared";

export default function OverviewStats({ runs, inspect, refresh }) {
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState([]);
  const [busy, setBusy] = useState(false);
  const [confirmAll, setConfirmAll] = useState(false);
  const [error, setError] = useState("");

  const visible = runs.filter(r => !filter || source(r.run_id) === filter);
  const visibleIds = visible.map(r => r.run_id);
  const selectedVisible = selected.filter(id => visibleIds.includes(id));
  const allSelected = visible.length > 0 && selectedVisible.length === visible.length;

  const sum = field => visible.reduce((n, run) => n + run[field], 0);
  const stats = [
    ["Total Runs", visible.length, "M5 4l15 8-15 8z"],
    ["Total Traces", sum("trace_count"), "M5 4v14h5M5 8h6M11 5h9v6h-9zM10 15h8v6h-8z"],
    ["Total Spans", sum("span_count"), "M3 5h11M7 12h14M4 19h6"],
    ["Failed Runs", visible.filter(r => r.status === "ERROR").length, "M12 3L2 20h20zM12 9v4m0 3v.5"]
  ];

  function toggleOne(runId) {
    setSelected(prev => (prev.includes(runId) ? prev.filter(id => id !== runId) : [...prev, runId]));
  }

  function toggleAll() {
    if (allSelected) {
      setSelected(prev => prev.filter(id => !visibleIds.includes(id)));
    } else {
      setSelected(prev => [...new Set([...prev, ...visibleIds])]);
    }
  }

  async function handleDeleteOne(runId) {
    setBusy(true);
    setError("");
    try {
      await deleteRun(runId);
      setSelected(prev => prev.filter(id => id !== runId));
      refresh();
    } catch (err) {
      setError("Failed to delete run. " + err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteSelected() {
    if (!selectedVisible.length) return;
    setBusy(true);
    setError("");
    try {
      await deleteRuns({ runIds: selectedVisible });
      setSelected(prev => prev.filter(id => !selectedVisible.includes(id)));
      refresh();
    } catch (err) {
      setError("Failed to delete selected runs. " + err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteAll() {
    setBusy(true);
    setError("");
    try {
      await deleteRuns({ deleteAll: true });
      setSelected([]);
      setConfirmAll(false);
      refresh();
    } catch (err) {
      setError("Failed to delete all runs. " + err.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <section className="stats">{stats.map(([label, value, path]) =>
      <div className="panel metric" key={label}>
        <div className="row">{label}<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg></div>
        <strong>{value.toLocaleString()}</strong>
      </div>)}</section>
    <section className="panel">
      <div className="row pad">
        <h2>Recent runs</h2>
        <div className="row">
          <select aria-label="Filter overview by source" value={filter} onChange={e => setFilter(e.target.value)} disabled={busy}>
            <option value="">All sources</option>
            {[...new Set(runs.map(r => source(r.run_id)))].map(s => <option key={s}>{s}</option>)}
          </select>
          {selectedVisible.length > 0 && !confirmAll && (
            <button type="button" className="danger" disabled={busy} onClick={handleDeleteSelected}>
              Delete selected ({selectedVisible.length})
            </button>
          )}
          {runs.length > 0 && !confirmAll && (
            <button type="button" className="danger" disabled={busy} onClick={() => setConfirmAll(true)}>
              Delete all
            </button>
          )}
          {confirmAll && (
            <span className="row">
              <span>Delete all {runs.length} runs?</span>
              <button type="button" className="danger" disabled={busy} onClick={handleDeleteAll}>Confirm</button>
              <button type="button" disabled={busy} onClick={() => setConfirmAll(false)}>Cancel</button>
            </span>
          )}
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      <table>
        <thead>
          <tr>
            <th className="check-cell">
              <input type="checkbox" aria-label="Select all runs" checked={allSelected} onChange={toggleAll} disabled={busy || !visible.length}/>
            </th>
            {["Run", "Source", "Traces", "Spans", "Status", "Last activity", "Action"].map(label => <th key={label}>{label}</th>)}
          </tr>
        </thead>
        <tbody>{visible.map(r =>
          <tr key={r.run_id} onClick={() => inspect(r.run_id)}>
            <td className="check-cell" data-label="Select" onClick={e => e.stopPropagation()}>
              <input type="checkbox" aria-label={"Select " + title(r.run_id)} checked={selected.includes(r.run_id)} onChange={() => toggleOne(r.run_id)} disabled={busy}/>
            </td>
            <td><button className="link">{title(r.run_id)}</button></td>
            <td data-label="Source">{source(r.run_id)}</td>
            <td data-label="Traces">{r.trace_count}</td>
            <td data-label="Spans">{r.span_count}</td>
            <td data-label="Status"><Status value={r.status}/></td>
            <td data-label="Last activity">{r.latest_at ? new Date(r.latest_at).toLocaleString(undefined, {dateStyle:"medium", timeStyle:"short"}) : "Unavailable"}</td>
            <td className="actions-cell" data-label="Action" onClick={e => e.stopPropagation()}>
              <button type="button" className="danger-link" disabled={busy} onClick={() => handleDeleteOne(r.run_id)}>Delete</button>
            </td>
          </tr>)}</tbody>
      </table>
      {!visible.length && <p>{runs.length ? "No runs match the selected source." : "No runs recorded yet."}</p>}
      <div className="row pad foot"><span>Totals reflect the selected source. Repeated executions with the same run ID are grouped.</span><a href="#traces">View all traces →</a></div>
    </section>
  </>;
}

