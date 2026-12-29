import { useState } from "react";
import { fetchEvalAnalytics, fetchRunComparison } from "../services/api";
import { source, title, useData, ms } from "../shared";
import roc from "../../../../../outputs/graphs/1_roc_curve_auc.png";
import pr from "../../../../../outputs/graphs/2_precision_recall_curve.png";

export default function AnalyticsSummary({ runs, message }) {
  const [compare, setCompare] = useState(false);
  return <>
    <div className="tabs">
      <button aria-pressed={!compare} onClick={() => setCompare(false)}>Synthetic benchmark</button>
      <button aria-pressed={compare} onClick={() => setCompare(true)}>A/B comparison</button>
    </div>
    {compare ? message || (runs.length < 2 ? <p>Record two runs to compare them.</p> : <Comparison runs={runs}/>) : <Benchmark/>}
  </>;
}

function Benchmark() {
  const { data, message } = useData(fetchEvalAnalytics);
  if (message) return message;
  if (!data.available) return <p role="alert">The benchmark database is unavailable.</p>;
  return <section className="panel">
    <div className="pad">
      <h2>Synthetic Evaluation Benchmark – {data.total_eval_records} Records</h2>
      <small>All scores and simulated latencies come from the synthetic dataset. Live API runs are excluded.</small>
    </div>
    <table>
      <thead><tr><th>Model</th><th>Accuracy @ 0.60</th><th>ROC-AUC</th><th>Average Precision</th><th>Average latency</th></tr></thead>
      <tbody>{data.models.map(m => <tr key={m.model_id}>
        <td>{m.model_name}</td>
        <td data-label="Accuracy @ 0.60">{(100 * m.accuracy_at_0_60).toFixed(2)}%</td>
        <td data-label="ROC-AUC">{m.roc_auc?.toFixed(4) ?? "Unavailable"}</td>
        <td data-label="Average Precision">{m.pr_average_precision?.toFixed(4) ?? "Unavailable"}</td>
        <td data-label="Average latency">{ms(m.avg_simulated_latency_ms)}</td>
      </tr>)}</tbody>
    </table>
    {data.total_eval_records === 500 && <div className="graphs pad">
      <a href={roc} target="_blank" rel="noreferrer"><img src={roc} alt="Synthetic ROC curves by model"/></a>
      <a href={pr} target="_blank" rel="noreferrer"><img src={pr} alt="Synthetic precision-recall curves by model"/></a>
    </div>}
  </section>;
}

function Comparison({ runs }) {
  const [pair, setPair] = useState([runs[0].run_id, runs[1].run_id]);
  const { data, message } = useData(fetchRunComparison, ...pair);
  const metrics = [
    ["Average latency", "avg_latency_ms", ms],
    ["P95 latency", "p95_latency_ms", ms],
    ["Span error rate", "error_rate", n => (100 * n).toFixed(2) + "%"],
    ["Total tokens", "total_tokens", String],
    ["Total cost", "total_cost_usd", n => "$" + n.toFixed(6)]
  ];
  return <section className="panel">
    <div className="pad">
      <h2>Compare recorded runs</h2>
      <div className="controls">{pair.map((id, index) =>
        <label key={index}>Run {index ? "B" : "A"} · {source(id)}
          <select value={id} onChange={e => {
            const next = e.target.value;
            setPair(pair[1 - index] === next ? [...pair].reverse() : pair.map((item,i) => i === index ? next : item));
          }}>
            {runs.map(r => <option value={r.run_id} key={r.run_id}>{title(r.run_id)} · {source(r.run_id)}</option>)}
          </select><small>{id}</small>
        </label>)}</div>
    </div>
    {message || <table>
      <thead><tr><th>Metric</th><th>Run A</th><th>Run B</th><th>Change (B − A)</th></tr></thead>
      <tbody>{metrics.map(([label, key, format]) =>
        <tr key={key}><td>{label}</td>
          {[data.run_a, data.run_b, data.deltas].map((item,i) =>
            <td key={i} data-label={["Run A","Run B","Change (B − A)"][i]}>{item[key] == null ? "Unavailable" : format(item[key])}</td>)}
        </tr>)}</tbody>
    </table>}
  </section>;
}


