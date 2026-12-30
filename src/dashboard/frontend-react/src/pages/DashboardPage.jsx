import { useEffect, useState } from "react";
import AnalyticsSummary from "../components/AnalyticsSummary";
import CustomPromptPanel from "../components/CustomPromptPanel";
import OverviewStats from "../components/OverviewStats";
import RunsExplorer from "../components/RunsExplorer";
import { fetchHealth, fetchRuns } from "../services/api";
import { useData } from "../shared";

const pages = { overview: "Overview", run: "Run Agent", traces: "Traces", evaluation: "Evaluation" };
function current() {
  const name = location.hash.slice(1);
  return Object.hasOwn(pages, name) ? name : "overview";
}

export default function DashboardPage() {
  const [page, setPage] = useState(current);
  const [selection, select] = useState({});
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion(v => v + 1);
  const health = useData(fetchHealth, version);
  const { data, message } = useData(fetchRuns, version);
  const online = health.data?.live_db_connected;
  useEffect(() => {
    function navigate() {
      setPage(current());
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);

  function inspect(run, trace) {
    select({ run, trace });
    location.hash = "traces";
  }

  return <>
    <header><div className="wrap bar">
      <a className="brand" href="#overview">
        <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true">
          <rect width="30" height="30" rx="7" fill="currentColor"/>
          <path d="M7 8h11M11 15h12M7 22h8" stroke="white" strokeWidth="3" strokeLinecap="round"/>
        </svg>AgentLens
      </a>
      <nav>{Object.entries(pages).map(([key, label]) =>
        <a key={key} href={"#" + key} aria-current={page === key ? "page" : undefined}>{label}</a>)}</nav>
      <span className={"connection " + (online ? "OK" : "")}>{online ? "API connected" : health.data || health.error ? "API unavailable" : "Connecting…"}</span>
    </div></header>
    <main className="wrap">
      <div className="row heading">
        <h1>{page === "traces" ? "Trace Explorer" : pages[page]}</h1>
        {["overview","traces"].includes(page) && <button onClick={refresh}>Refresh</button>}
      </div>
      <div hidden={page !== "run"}><CustomPromptPanel inspect={inspect} refresh={refresh}/></div>
      {page === "overview" && (message || <OverviewStats runs={data.runs} inspect={inspect} refresh={refresh}/>)}
      {page === "traces" && (message || <RunsExplorer runs={data.runs} selection={selection} select={select} refresh={refresh}/>)}
      {page === "evaluation" && <AnalyticsSummary runs={data?.runs} message={message}/>}
    </main>
  </>;
}

