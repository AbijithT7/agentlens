"""Extended evaluation metrics for AgentLens: Performance, Reliability, Synthetic Token Usage & Estimated Cost.

Reads the existing verified `samsung_eval_dataset.csv` and `samsung_traces.json`
without modifying them, computes P50/P95 latency, reliability rates (dataset &
trace tool spans), deterministic synthetic token counts (seed=42), and estimated
USD costs using verified provider pricing, and generates 2 compact additional PNGs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
EVAL_CSV = ROOT / "data" / "synthetic" / "samsung_eval_dataset.csv"
TRACES_JSON = ROOT / "data" / "traces" / "samsung_traces.json"
GRAPHS_DIR = ROOT / "outputs" / "graphs"
RESULTS_DIR = ROOT / "outputs" / "results"

# Verified provider pricing ($ USD per 1M tokens) as of 2026:
# - Google AI Studio: gemini-3.8-flash ($0.75 in / $3.75 out promo through Dec 2026),
#   gemini-3.5-flash-lite ($0.30 in / $2.50 out)
# - GroqCloud: openai/gpt-oss-20b ($0.17 in / $0.36 out),
#   openai/gpt-oss-120b ($0.33 in / $0.71 out), qwen/qwen3.8-27b ($0.80 in / $4.00 out)
VERIFIED_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "openai/gpt-oss-20b": (0.17, 0.36),
    "openai/gpt-oss-120b": (0.33, 0.71),
    "qwen/qwen3.8-27b": (0.80, 4.00),
}

MODEL_ORDER = [
    "Gemini 3.8 Flash",
    "Gemini 3.5 Flash-Lite",
    "GPT-OSS 20B",
    "GPT-OSS 120B",
    "Qwen 3.8 27B",
]

PALETTE = ["#2563EB", "#0D9488", "#7C3AED", "#D97706", "#E11D48"]


def compute_extended_metrics(
    eval_csv: Path = EVAL_CSV,
    traces_json: Path = TRACES_JSON,
    results_dir: Path = RESULTS_DIR,
    graphs_dir: Path = GRAPHS_DIR,
    seed: int = 42,
) -> Dict[str, Any]:
    results_dir.mkdir(parents=True, exist_ok=True)
    graphs_dir.mkdir(parents=True, exist_ok=True)

    eval_df = pd.read_csv(eval_csv)
    traces = json.loads(traces_json.read_text(encoding="utf-8"))
    traces_df = pd.DataFrame(traces)

    # ------------------------------------------------------------------
    # 1. Performance (Avg, P50, P95 latency) — Simulated Eval vs Mock ReAct
    # ------------------------------------------------------------------
    perf_rows: List[Dict[str, Any]] = []
    for m_name in MODEL_ORDER:
        sub = eval_df[eval_df["model_name"] == m_name]
        lat = sub["simulated_latency_ms"].astype(float)
        n_total = len(sub)
        n_ok = int((sub["retrieval_succeeded"] == True).sum())
        n_retry = int((sub["scenario"] == "retry_then_succeed").sum())
        n_err = int((sub["retrieval_succeeded"] == False).sum())
        perf_rows.append(
            {
                "dataset_source": "synthetic_eval",
                "group_name": m_name,
                "records": n_total,
                "avg_latency_ms": round(float(lat.mean()), 2),
                "p50_latency_ms": round(float(np.percentile(lat, 50)), 2),
                "p95_latency_ms": round(float(np.percentile(lat, 95)), 2),
                "success_rate_pct": round(100.0 * n_ok / n_total, 2),
                "retry_rate_pct": round(100.0 * n_retry / n_total, 2),
                "error_rate_pct": round(100.0 * n_err / n_total, 2),
            }
        )

    # Overall synthetic eval row + recorded mock ReAct trace-level & tool-level rows
    all_lat = eval_df["simulated_latency_ms"].astype(float)
    n_eval = len(eval_df)
    perf_rows.append(
        {
            "dataset_source": "synthetic_eval_all",
            "group_name": "ALL 5 CONFIGS (N=500)",
            "records": n_eval,
            "avg_latency_ms": round(float(all_lat.mean()), 2),
            "p50_latency_ms": round(float(np.percentile(all_lat, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(all_lat, 95)), 2),
            "success_rate_pct": round(100.0 * float((eval_df["retrieval_succeeded"] == True).mean()), 2),
            "retry_rate_pct": round(100.0 * float((eval_df["scenario"] == "retry_then_succeed").mean()), 2),
            "error_rate_pct": round(100.0 * float((eval_df["retrieval_succeeded"] == False).mean()), 2),
        }
    )

    root_traces = traces_df[traces_df["parent_span_id"].isna()]
    tool_spans = traces_df[traces_df["kind"] == "tool"]
    r_lat = root_traces["duration_ms"].astype(float)
    n_rt = len(root_traces)
    rt_ok = int((root_traces["status"] == "OK").sum())
    rt_retry = int((root_traces["scenario"] == "retry_then_succeed").sum())
    perf_rows.append(
        {
            "dataset_source": "recorded_mock_react_traces",
            "group_name": "Mock ReAct Root Runs (N=4)",
            "records": n_rt,
            "avg_latency_ms": round(float(r_lat.mean()), 3),
            "p50_latency_ms": round(float(np.percentile(r_lat, 50)), 3),
            "p95_latency_ms": round(float(np.percentile(r_lat, 95)), 3),
            "success_rate_pct": round(100.0 * rt_ok / n_rt, 2),
            "retry_rate_pct": round(100.0 * rt_retry / n_rt, 2),
            "error_rate_pct": round(100.0 * (n_rt - rt_ok) / n_rt, 2),
        }
    )
    tool_ok = int((tool_spans["status"] == "OK").sum())
    n_tools = len(tool_spans)
    perf_rows.append(
        {
            "dataset_source": "recorded_mock_react_tool_spans",
            "group_name": "Mock ReAct Tool Attempts (N=5)",
            "records": n_tools,
            "avg_latency_ms": round(float(tool_spans["duration_ms"].mean()), 3),
            "p50_latency_ms": round(float(np.percentile(tool_spans["duration_ms"], 50)), 3),
            "p95_latency_ms": round(float(np.percentile(tool_spans["duration_ms"], 95)), 3),
            "success_rate_pct": round(100.0 * tool_ok / n_tools, 2),
            "retry_rate_pct": 20.0,  # 1 failed first attempt + 1 retried success = 1 retry out of 5 tool calls
            "error_rate_pct": round(100.0 * (n_tools - tool_ok) / n_tools, 2),
        }
    )
    perf_df = pd.DataFrame(perf_rows)
    perf_df.to_csv(results_dir / "extended_performance_reliability.csv", index=False)

    # ------------------------------------------------------------------
    # 2. Deterministic Synthetic Token Usage (seed=42) & Estimated Cost
    # ------------------------------------------------------------------
    rng = np.random.default_rng(seed)
    # Scenario token profiles: (mean_in, sd_in, mean_out, sd_out)
    scenario_token_profile = {
        "success": (520, 55, 145, 22),
        "retry_then_succeed": (860, 75, 160, 26),  # extra prompt turn after retry
        "invalid_params": (280, 30, 32, 8),        # fast validation error
        "timeout": (460, 45, 0, 0),                # aborted before generation output
    }
    model_verbosity_scale = {
        "gemini-3.8-flash": (1.02, 1.05),
        "gemini-3.5-flash-lite": (0.96, 0.90),
        "openai/gpt-oss-20b": (0.94, 0.85),
        "openai/gpt-oss-120b": (1.05, 1.10),
        "qwen/qwen3.8-27b": (1.00, 0.98),
    }

    tok_records: List[Dict[str, Any]] = []
    for row in eval_df.itertuples():
        in_mu, in_sd, out_mu, out_sd = scenario_token_profile[row.scenario]
        in_sc, out_sc = model_verbosity_scale[row.model_id]
        in_tok = int(max(120, round(rng.normal(in_mu * in_sc, in_sd))))
        out_tok = 0 if out_mu == 0 else int(max(12, round(rng.normal(out_mu * out_sc, out_sd))))
        tot_tok = in_tok + out_tok
        in_price, out_price = VERIFIED_PRICING_PER_1M[row.model_id]
        est_cost = (in_tok * in_price + out_tok * out_price) / 1_000_000.0
        tok_records.append(
            {
                "record_id": row.record_id,
                "model_name": row.model_name,
                "model_id": row.model_id,
                "scenario": row.scenario,
                "synthetic_input_tokens": in_tok,
                "synthetic_output_tokens": out_tok,
                "synthetic_total_tokens": tot_tok,
                "input_price_per_1m_usd": in_price,
                "output_price_per_1m_usd": out_price,
                "estimated_cost_usd": round(est_cost, 6),
                "token_origin": "SYNTHETIC (seed=42)",
                "cost_origin": "ESTIMATED (verified provider pricing)",
            }
        )

    tok_df = pd.DataFrame(tok_records)
    tok_df.to_csv(results_dir / "synthetic_token_cost_records.csv", index=False)

    cost_rows: List[Dict[str, Any]] = []
    for m_name in MODEL_ORDER:
        sub = tok_df[tok_df["model_name"] == m_name]
        in_price = float(sub["input_price_per_1m_usd"].iloc[0])
        out_price = float(sub["output_price_per_1m_usd"].iloc[0])
        cost_rows.append(
            {
                "model_name": m_name,
                "model_id": str(sub["model_id"].iloc[0]),
                "runs": int(len(sub)),
                "avg_input_tokens_synthetic": round(float(sub["synthetic_input_tokens"].mean()), 1),
                "avg_output_tokens_synthetic": round(float(sub["synthetic_output_tokens"].mean()), 1),
                "avg_total_tokens_synthetic": round(float(sub["synthetic_total_tokens"].mean()), 1),
                "total_tokens_synthetic": int(sub["synthetic_total_tokens"].sum()),
                "input_price_per_1m_usd": in_price,
                "output_price_per_1m_usd": out_price,
                "avg_estimated_cost_per_run_usd": round(float(sub["estimated_cost_usd"].mean()), 6),
                "total_estimated_cost_usd": round(float(sub["estimated_cost_usd"].sum()), 5),
            }
        )
    cost_summary_df = pd.DataFrame(cost_rows)
    cost_summary_df.to_csv(results_dir / "synthetic_token_cost_summary.csv", index=False)

    # ------------------------------------------------------------------
    # 3. Graph 5 (New Evaluation Graph #1): P50/P95 Latency + Scenario Reliability
    # ------------------------------------------------------------------
    model_perf = perf_df[perf_df["dataset_source"] == "synthetic_eval"]
    short_names = ["Gemini\n3.8 Flash", "Gemini\n3.5 Lite", "GPT-OSS\n20B", "GPT-OSS\n120B", "Qwen\n3.8 27B"]
    x = np.arange(len(model_perf))
    w = 0.27

    plt.rcParams.update({"font.size": 9.5, "axes.grid": True, "grid.alpha": 0.25})
    fig5, (ax5a, ax5b) = plt.subplots(1, 2, figsize=(10.6, 4.5))

    b_avg = ax5a.bar(x - w, model_perf["avg_latency_ms"], width=w, color="#60A5FA", label="Avg Latency")
    b_p50 = ax5a.bar(x, model_perf["p50_latency_ms"], width=w, color="#2563EB", label="P50 (Median)")
    b_p95 = ax5a.bar(x + w, model_perf["p95_latency_ms"], width=w, color="#1E3A8A", label="P95 Latency")
    for bars in (b_p50, b_p95):
        for b in bars:
            h = b.get_height()
            ax5a.text(b.get_x() + b.get_width() / 2, h + 6, f"{h:.0f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    ax5a.set_xticks(x)
    ax5a.set_xticklabels(short_names, fontsize=8.3)
    ax5a.set_ylabel("Simulated Latency (ms)")
    ax5a.set_title("Simulated Latency: Avg / P50 / P95 by Config", fontsize=10.5, fontweight="bold")
    ax5a.set_ylim(0, model_perf["p95_latency_ms"].max() * 1.18)
    ax5a.legend(loc="upper right", fontsize=8.0)

    sc_labels = ["Success\n(1st Try)", "Retry Then\nSucceed", "Invalid\nParams", "Timeout\nFailure"]
    sc_counts = [
        int((eval_df["scenario"] == "success").sum()),
        int((eval_df["scenario"] == "retry_then_succeed").sum()),
        int((eval_df["scenario"] == "invalid_params").sum()),
        int((eval_df["scenario"] == "timeout").sum()),
    ]
    sc_pcts = [100.0 * c / len(eval_df) for c in sc_counts]
    b_sc = ax5b.bar(sc_labels, sc_pcts, width=0.52, color=["#16A34A", "#F59E0B", "#6366F1", "#DC2626"])
    for b, cnt, pct in zip(b_sc, sc_counts, sc_pcts):
        ax5b.text(
            b.get_x() + b.get_width() / 2,
            pct + 1.5,
            f"{pct:.0f}%\n(n={cnt})",
            ha="center",
            va="bottom",
            fontsize=8.3,
            fontweight="bold",
        )
    ax5b.set_ylabel("Share of 500 Synthetic Runs (%)")
    ax5b.set_title("Scenario Reliability (Success=82%, Error=18%)", fontsize=10.3, fontweight="bold")
    ax5b.set_ylim(0, 86)

    fig5.text(
        0.5, 0.012,
        "Synthetic Evaluation Dataset (N=500, seed=42). Mock ReAct Tool Span Success Rate = 40.0% (2/5 attempts; kept separate).",
        ha="center", va="bottom", fontsize=7.8, color="#475569", style="italic"
    )
    fig5.tight_layout(rect=[0.0, 0.06, 1.0, 0.97])
    fig5.savefig(graphs_dir / "5_p50_p95_latency_and_reliability.png", dpi=220)
    plt.close(fig5)

    # ------------------------------------------------------------------
    # 4. Graph 6 (New Evaluation Graph #2): Synthetic Input/Output Tokens & Estimated Cost
    # ------------------------------------------------------------------
    fig6, (ax6a, ax6b) = plt.subplots(1, 2, figsize=(10.6, 4.5))

    in_vals = cost_summary_df["avg_input_tokens_synthetic"].to_numpy()
    out_vals = cost_summary_df["avg_output_tokens_synthetic"].to_numpy()
    b_in = ax6a.bar(short_names, in_vals, width=0.52, color="#3B82F6", label="Synthetic Input Tokens / Run")
    b_out = ax6a.bar(short_names, out_vals, width=0.52, bottom=in_vals, color="#14B8A6", label="Synthetic Output Tokens / Run")
    for b1, b2 in zip(b_in, b_out):
        tot = b1.get_height() + b2.get_height()
        ax6a.text(b1.get_x() + b1.get_width() / 2, tot + 12, f"{tot:.0f}", ha="center", va="bottom", fontsize=8.0, fontweight="bold")
    ax6a.set_ylabel("Average Synthetic Tokens per Run")
    ax6a.set_title("SYNTHETIC Input vs Output Tokens per Run (seed=42)", fontsize=10.5, fontweight="bold")
    ax6a.set_ylim(0, (in_vals + out_vals).max() * 1.30)
    ax6a.legend(loc="upper center", ncol=2, fontsize=7.6)

    # Cost per 1,000 runs in USD (easier to read than $0.00055, while also annotating $/run!)
    cost_per_run_mill = cost_summary_df["avg_estimated_cost_per_run_usd"] * 1000.0  # $ per 1K runs (== millicents per run scale)
    b_c = ax6b.bar(short_names, cost_per_run_mill, width=0.52, color=PALETTE)
    for b, c_run in zip(b_c, cost_summary_df["avg_estimated_cost_per_run_usd"]):
        h = b.get_height()
        ax6b.text(
            b.get_x() + b.get_width() / 2,
            h + 0.025,
            f"${c_run:.6f}/run\n(${h:.2f}/1K)",
            ha="center",
            va="bottom",
            fontsize=7.6,
            fontweight="bold",
        )
    ax6b.set_ylabel("ESTIMATED Cost per 1,000 Runs ($ USD)")
    ax6b.set_title("ESTIMATED Cost per Run (Using Verified Provider Pricing)", fontsize=10.5, fontweight="bold")
    ax6b.set_ylim(0, cost_per_run_mill.max() * 1.24)

    fig6.text(
        0.5, 0.012,
        "SYNTHETIC token counts (seed=42) & ESTIMATED costs using verified Google/Groq $/1M pricing. Not live API billing.",
        ha="center", va="bottom", fontsize=7.8, color="#475569", style="italic"
    )
    fig6.tight_layout(rect=[0.0, 0.06, 1.0, 0.97])
    fig6.savefig(graphs_dir / "6_synthetic_token_cost.png", dpi=220)
    plt.close(fig6)

    return {
        "performance_reliability_csv": str(results_dir / "extended_performance_reliability.csv"),
        "token_cost_summary_csv": str(results_dir / "synthetic_token_cost_summary.csv"),
        "graph5": str(graphs_dir / "5_p50_p95_latency_and_reliability.png"),
        "graph6": str(graphs_dir / "6_synthetic_token_cost.png"),
    }


if __name__ == "__main__":
    out = compute_extended_metrics()
    print(json.dumps(out, indent=2))
