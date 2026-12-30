import { useState } from "react";
import { useData, source, title } from "../shared";
import { deleteRun, fetchTracesForRun } from "../services/api";
import TracesExplorer from "./TracesExplorer";
import TraceWaterfall from "./TraceWaterfall";

export default function RunsExplorer({ runs, selection, select, refresh }) {
  const run = runs.find(r => r.run_id === selection.run) || runs[0];
  if (!run) return <p>No traces yet. <a href="#run">Run an agent</a></p>;
  return <Explorer key={run.run_id} runs={runs} run={run.run_id} selected={selection.trace} select={select} refresh={refresh}/>;
}

function Explorer({ runs, run, selected, select, refresh }) {
  const { data, message } = useData(fetchTracesForRun, run);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const trace = data?.traces.find(t => t.trace_id === selected) || data?.traces[0];

  async function handleDeleteRun() {
    setBusy(true);
    setError("");
    try {
      await deleteRun(run);
      select({});
      refresh();
    } catch (err) {
      setError("Failed to delete run. " + err.message);
    } finally {
      setBusy(false);
    }
  }

  return <div className="explorer">
    <aside className="panel">
      <div className="pad">
        <label>Recent runs<select value={run} disabled={busy} onChange={e => select({run: e.target.value})}>
          {runs.map(r => <option key={r.run_id} value={r.run_id}>{title(r.run_id)} · {source(r.run_id)}</option>)}
        </select></label>
        <div className="row">
          <small>{source(run)} · {run}</small>
          <button type="button" className="danger-link" disabled={busy} onClick={handleDeleteRun}>Delete run</button>
        </div>
        {error && <p role="alert">{error}</p>}
      </div>
      {message || <TracesExplorer traces={data.traces} selected={trace?.trace_id} onSelect={id => select({run, trace:id})}/>}
    </aside>
    {trace && <TraceWaterfall key={trace.trace_id} id={trace.trace_id}/>}
  </div>;
}

