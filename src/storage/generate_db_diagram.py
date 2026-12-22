"""Generate the database & storage architecture diagram for `database_module/`."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


OUT_DIR = Path(__file__).resolve().parents[2] / "docs" / "architecture" / "diagrams"


def _box(ax, x: float, y: float, w: float, h: float, title: str, body: str, fc: str, ec: str, ls: str = "-") -> None:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.6,rounding_size=2.0",
        facecolor=fc,
        edgecolor=ec,
        linewidth=1.8,
        linestyle=ls,
        zorder=2,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=10.2, fontweight="bold", color="#0F172A", zorder=3)
    ax.text(x + w / 2, y + h * 0.28, body, ha="center", va="center", fontsize=8.4, color="#334155", zorder=3)


def _arrow(ax, x1: float, y1: float, x2: float, y2: float, dashed: bool = False) -> None:
    arr = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>,head_length=6,head_width=3.5",
        linewidth=1.8,
        linestyle="--" if dashed else "-",
        color="#64748B" if dashed else "#1E293B",
        zorder=4,
    )
    ax.add_patch(arr)


def generate_diagram() -> str:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(11.5, 5.2))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(2.5, 95, "AgentLens – Database, Storage & Analytical Query Architecture", fontsize=13.5, fontweight="bold", color="#0F172A", va="top")
    ax.text(2.5, 89, "Standalone DuckDB + Parquet pipeline (working) alongside OTel Collector (planned connection)", fontsize=9.5, color="#475569", va="top")

    # Top row: Currently working DuckDB + Parquet ingestion pipeline
    _box(ax, 2, 50, 17, 27, "Input Datasets", "Samsung Traces (JSON)\n+ Eval Dataset (CSV)", "#DCE8F3", "#2F80C8")
    _box(ax, 22, 50, 16, 27, "Python Ingestion", "database_setup.py\nLoad & Clean Types", "#DCE8F3", "#2F80C8")
    _box(ax, 41, 50, 17, 27, "DuckDB Database", "agentlens.db\nsamsung_traces (15)\nsamsung_eval (500)", "#CCFBF1", "#0D9488")
    _box(ax, 61, 50, 17, 27, "SQL Queries", "database_queries.py\n6 Analytical CSVs", "#DCE8F3", "#2F80C8")
    _box(ax, 81, 50, 17, 27, "Parquet Export", "parquet_export.py\n*.parquet + Read-Back", "#CCFBF1", "#0D9488")

    _arrow(ax, 19, 63.5, 22, 63.5)
    _arrow(ax, 38, 63.5, 41, 63.5)
    _arrow(ax, 58, 63.5, 61, 63.5)
    _arrow(ax, 78, 63.5, 81, 63.5)

    # Bottom row: Planned OTel Collector connection (separate, dashed)
    _box(ax, 14, 14, 24, 22, "OTel Collector Config", "otel-collector.yaml\ngRPC :4317 | HTTP :4318\nmemory_limiter + batch", "#F1F5F9", "#64748B", ls="--")
    _box(ax, 45, 14, 40, 22, "Planned Live Ingestion Connection", "Future Milestone: Direct OTLP Collector -> DuckDB\n(Not connected today; verified independently via YAML)", "#F1F5F9", "#64748B", ls="--")
    _arrow(ax, 38, 25, 45, 25, dashed=True)

    out_path = OUT_DIR / "database_architecture.png"
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    print("Generated diagram:", out_path)
    return str(out_path)


if __name__ == "__main__":
    generate_diagram()
