"""AgentLens Evaluation Engine (4 Core Metrics & 4 Graphs).

Reads DuckDB (`outputs/database/agentlens_samsung.duckdb`), computes:
1. ROC curve + ROC-AUC across the 5 simulated configurations (valid retrievals only)
2. Precision-Recall curve + Average Precision across the 5 simulated configurations
3. Relevance classification accuracy at threshold = 0.60 (`predicted_score >= 0.60`)
4. Scenario latency comparison (Simulated Evaluation vs Measured Mock ReAct Latency)

Timeout and invalid-parameter failures are NEVER treated as successfully retrieved documents.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


BASE_DIR = Path(__file__).resolve().parents[2]
DUCKDB_PATH = BASE_DIR / "database" / "agentlens.db"
GRAPHS_DIR = BASE_DIR / "outputs" / "graphs"
RESULTS_DIR = BASE_DIR / "outputs" / "results"

THRESHOLD = 0.60
PALETTE = ["#2F80C8", "#10B981", "#6366F1", "#F59E0B", "#EC4899"]
DISCLAIMER = (
    "Results are generated using synthetic evaluation data (seed = 42).\n"
    "These results demonstrate the AgentLens evaluation workflow and do not represent live LLM benchmarking."
)

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "DejaVu Sans", "Arial"],
        "axes.edgecolor": "#CBD5E1",
        "axes.grid": True,
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.alpha": 0.7,
        "figure.facecolor": "white",
        "axes.facecolor": "#F8FAFC",
    }
)


def _safe_div(num: float, den: float) -> float:
    return float(num) / float(den) if den else 0.0


def _save(fig: plt.Figure, out_path: Path, footer: str = DISCLAIMER) -> None:
    fig.text(0.5, 0.012, footer, ha="center", va="bottom", fontsize=7.8, color="#475569", style="italic")
    fig.tight_layout(rect=[0.0, 0.06, 1.0, 0.97])
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def run_evaluation(
    duckdb_path: Path = DUCKDB_PATH,
    graphs_dir: Path = GRAPHS_DIR,
    results_dir: Path = RESULTS_DIR,
    threshold: float = THRESHOLD,
) -> Dict[str, Any]:
    graphs_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(duckdb_path), read_only=True)
    eval_df = con.execute("SELECT * FROM samsung_eval").fetchdf()
    react_df = con.execute(
        """
        SELECT query_id, scenario,
               MAX(CASE WHEN parent_span_id IS NULL THEN duration_ms END) AS measured_react_ms
        FROM samsung_traces
        GROUP BY query_id, scenario
        """
    ).fetchdf()
    con.close()

    # Only records where retrieval actually executed (`success` or `retry_then_succeed`)
    valid_ret = eval_df[eval_df["retrieval_succeeded"] == True].dropna(subset=["predicted_score"]).copy()

    model_order = [
        "Gemini 3.8 Flash",
        "Gemini 3.5 Flash-Lite",
        "GPT-OSS 20B",
        "GPT-OSS 120B",
        "Qwen 3.8 27B",
    ]

    summary_rows: List[Dict[str, Any]] = []
    cls_rows: List[Dict[str, Any]] = []

    # --- Graph 1: ROC Curve with AUC ---
    fig1, ax1 = plt.subplots(figsize=(7.4, 5.0))
    for idx, m_name in enumerate(model_order):
        sub = valid_ret[valid_ret["model_name"] == m_name]
        y_true = sub["ground_truth_relevant"].astype(int).to_numpy()
        y_score = sub["predicted_score"].astype(float).to_numpy()
        y_pred = (y_score >= threshold).astype(int)

        if len(np.unique(y_true)) >= 2:
            fpr, tpr, _ = roc_curve(y_true, y_score)
            roc_auc = float(roc_auc_score(y_true, y_score))
            pr_ap = float(average_precision_score(y_true, y_score))
            ax1.plot(fpr, tpr, lw=2.2, color=PALETTE[idx], label=f"{m_name} (AUC = {roc_auc:.3f})")
        else:
            roc_auc = float("nan")
            pr_ap = float("nan")

        tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
        acc = _safe_div(tp + tn, tp + tn + fp + fn)
        prec = _safe_div(tp, tp + fp)
        rec = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * prec * rec, prec + rec)

        model_id = str(sub["model_id"].iloc[0])
        summary_rows.append(
            {
                "model_name": m_name,
                "model_id": model_id,
                "total_records": int(len(eval_df[eval_df["model_name"] == m_name])),
                "valid_retrieval_records": int(len(sub)),
                "excluded_failure_records": int(len(eval_df[eval_df["model_name"] == m_name]) - len(sub)),
                "threshold": threshold,
                "roc_auc": round(roc_auc, 4),
                "pr_average_precision": round(pr_ap, 4),
                "tp": int(tp),
                "tn": int(tn),
                "fp": int(fp),
                "fn": int(fn),
                "retrieval_accuracy": round(acc, 4),
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1_score": round(f1, 4),
                "avg_simulated_latency_ms": round(float(eval_df[eval_df["model_name"] == m_name]["simulated_latency_ms"].mean()), 2),
            }
        )
        cls_rows.append(
            {
                "model_name": m_name,
                "model_id": model_id,
                "threshold": threshold,
                "n_valid_retrievals": int(len(sub)),
                "tp": int(tp),
                "tn": int(tn),
                "fp": int(fp),
                "fn": int(fn),
                "correct_predictions": int(tp + tn),
                "retrieval_accuracy": round(acc, 4),
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1_score": round(f1, 4),
            }
        )

    ax1.plot([0, 1], [0, 1], "k--", lw=1.2, alpha=0.6, label="Random Baseline (AUC = 0.500)")
    ax1.set_title("Graph 1: ROC Curve Across 5 Simulated Configurations (Valid Retrievals)", fontsize=11.8, fontweight="bold")
    ax1.set_xlabel("False Positive Rate (FPR)")
    ax1.set_ylabel("True Positive Rate (TPR)")
    ax1.legend(loc="lower right", fontsize=8.8)
    _save(fig1, graphs_dir / "1_roc_curve_auc.png")

    # --- Graph 2: Precision-Recall Curve ---
    fig2, ax2 = plt.subplots(figsize=(7.4, 5.0))
    for idx, m_name in enumerate(model_order):
        sub = valid_ret[valid_ret["model_name"] == m_name]
        y_true = sub["ground_truth_relevant"].astype(int).to_numpy()
        y_score = sub["predicted_score"].astype(float).to_numpy()
        if len(np.unique(y_true)) >= 2:
            prec_arr, rec_arr, _ = precision_recall_curve(y_true, y_score)
            ap = float(average_precision_score(y_true, y_score))
            ax2.plot(rec_arr, prec_arr, lw=2.2, color=PALETTE[idx], label=f"{m_name} (AP = {ap:.3f})")
    pos_rate = float(valid_ret["ground_truth_relevant"].mean())
    ax2.axhline(pos_rate, color="#64748B", ls="--", lw=1.2, label=f"Positive Rate Baseline ({pos_rate:.2f})")
    ax2.set_title("Graph 2: Precision-Recall Curve (5 Simulated Configurations)", fontsize=11.8, fontweight="bold")
    ax2.set_xlabel("Recall")
    ax2.set_ylabel("Precision")
    ax2.set_ylim(0.35, 1.03)
    ax2.legend(loc="lower left", fontsize=8.8)
    _save(fig2, graphs_dir / "2_precision_recall_curve.png")

    # --- Graph 3: Relevance Classification Accuracy @ 0.60 ---
    summary_df = pd.DataFrame(summary_rows)
    cls_df = pd.DataFrame(cls_rows)

    fig3, ax3 = plt.subplots(figsize=(7.6, 4.9))
    bars = ax3.bar(
        summary_df["model_name"],
        summary_df["retrieval_accuracy"] * 100.0,
        color=PALETTE,
        width=0.55,
    )
    for b, row in zip(bars, summary_df.itertuples()):
        h = b.get_height()
        ax3.text(
            b.get_x() + b.get_width() / 2,
            h + 1.2,
            f"{h:.1f}%\n(F1={row.f1_score:.2f})",
            ha="center",
            va="bottom",
            fontsize=8.6,
            fontweight="bold",
        )
    ax3.set_title("Relevance Classification Accuracy @ 0.60", fontsize=12.0, fontweight="bold")
    ax3.set_ylabel("Classification Accuracy (%)")
    ax3.set_ylim(0, 108)
    ax3.tick_params(axis="x", rotation=12)
    _save(
        fig3,
        graphs_dir / "3_retrieval_accuracy.png",
        footer=(
            "Documents with relevance scores >= 0.60 are classified as relevant (n=82 valid retrievals/config).\n"
            "Results use synthetic evaluation data (seed = 42) and do not represent live LLM benchmarking."
        ),
    )

    # --- Graph 4: Latency Comparison across 4 Scenarios ---
    scenario_order = ["success", "retry_then_succeed", "invalid_params", "timeout"]
    scenario_labels = ["Success", "Retry Then\nSucceed", "Invalid\nParameters", "Timeout"]

    sim_lat = (
        eval_df.groupby("scenario", as_index=False)["simulated_latency_ms"]
        .mean()
        .set_index("scenario")
        .reindex(scenario_order)
    )
    meas_lat = (
        react_df.groupby("scenario", as_index=False)["measured_react_ms"]
        .mean()
        .set_index("scenario")
        .reindex(scenario_order)
    )

    lat_summary_df = pd.DataFrame(
        {
            "scenario": scenario_order,
            "simulated_eval_count": [int((eval_df["scenario"] == s).sum()) for s in scenario_order],
            "avg_simulated_latency_ms": [round(float(sim_lat.loc[s, "simulated_latency_ms"]), 2) for s in scenario_order],
            "measured_mock_react_traces": [int((react_df["scenario"] == s).sum()) for s in scenario_order],
            "avg_measured_mock_react_ms": [round(float(meas_lat.loc[s, "measured_react_ms"]), 3) for s in scenario_order],
        }
    )

    fig4, (ax4a, ax4b) = plt.subplots(1, 2, figsize=(10.2, 4.7))
    b_sim = ax4a.bar(
        scenario_labels,
        lat_summary_df["avg_simulated_latency_ms"],
        color=["#10B981", "#F59E0B", "#6366F1", "#EF4444"],
        width=0.55,
    )
    for b in b_sim:
        h = b.get_height()
        ax4a.text(b.get_x() + b.get_width() / 2, h + 10, f"{h:.1f} ms", ha="center", va="bottom", fontsize=8.8, fontweight="bold")
    ax4a.set_title("Simulated Evaluation Latency (N=500 Records)", fontsize=10.8, fontweight="bold")
    ax4a.set_ylabel("Average Simulated Latency (ms)")
    ax4a.set_ylim(0, lat_summary_df["avg_simulated_latency_ms"].max() * 1.20)

    b_meas = ax4b.bar(
        scenario_labels,
        lat_summary_df["avg_measured_mock_react_ms"],
        color=["#10B981", "#F59E0B", "#6366F1", "#EF4444"],
        width=0.55,
    )
    for b in b_meas:
        h = b.get_height()
        ax4b.text(b.get_x() + b.get_width() / 2, h + 1.2, f"{h:.2f} ms", ha="center", va="bottom", fontsize=8.8, fontweight="bold")
    ax4b.set_title("Measured Mock ReAct Latency (samsung_traces.json)", fontsize=10.8, fontweight="bold")
    ax4b.set_ylabel("Measured Mock Execution Latency (ms)")
    ax4b.set_ylim(0, lat_summary_df["avg_measured_mock_react_ms"].max() * 1.22)

    fig4.suptitle("Graph 4: Latency Comparison Across 4 Scenarios (Simulated vs Measured Mock ReAct)", fontsize=11.8, fontweight="bold", y=0.98)
    _save(
        fig4,
        graphs_dir / "4_latency_comparison.png",
        footer=(
            "Left: Synthetic evaluation latency (seed = 42) | Right: Measured mock ReAct execution (50 ms simulated sleep on timeout).\n"
            "These two latency measurements come from separate datasets and are not directly comparable."
        ),
    )

    # Export CSVs
    summary_df.to_csv(results_dir / "evaluation_summary.csv", index=False)
    cls_df.to_csv(results_dir / "retrieval_classification.csv", index=False)
    lat_summary_df.to_csv(results_dir / "latency_summary.csv", index=False)

    return {
        "evaluation_summary_csv": str(results_dir / "evaluation_summary.csv"),
        "retrieval_classification_csv": str(results_dir / "retrieval_classification.csv"),
        "latency_summary_csv": str(results_dir / "latency_summary.csv"),
        "graphs": [str(p) for p in sorted(graphs_dir.glob("*.png"))],
    }


if __name__ == "__main__":
    out = run_evaluation()
    print(json.dumps(out, indent=2))
