import { useData, source, title } from "../shared";
import { fetchTracesForRun } from "../services/api";
import TracesExplorer from "./TracesExplorer";
import TraceWaterfall from "./TraceWaterfall";

export default function RunsExplorer({ runs, selection, select }) {
  const run = runs.find(r => r.run_id === selection.run) || runs[0];
  if (!run) return <p>No traces yet. <a href="#run">Run an agent</a></p>;
  return <Explorer key={run.run_id} runs={runs} run={run.run_id} selected={selection.trace} select={select}/>;
}

function Explorer({ runs, run, selected, select }) {
  const { data, message } = useData(fetchTracesForRun, run);
  const trace = data?.traces.find(t => t.trace_id === selected) || data?.traces[0];
  return <div className="explorer">
    <aside className="panel">
      <div className="pad">
        <label>Recent runs<select value={run} onChange={e => select({run: e.target.value})}>
          {runs.map(r => <option key={r.run_id} value={r.run_id}>{title(r.run_id)} · {source(r.run_id)}</option>)}
        </select></label>
        <small>{source(run)} · {run}</small>
      </div>
      {message || <TracesExplorer traces={data.traces} selected={trace?.trace_id} onSelect={id => select({run, trace:id})}/>}
    </aside>
    {trace && <TraceWaterfall key={trace.trace_id} id={trace.trace_id}/>}
  </div>;
}

