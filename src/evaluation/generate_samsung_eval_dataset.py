"""Generate 500 synthetic Samsung evaluation records (100 shared samples x 5 model configs).

Fixed random seed = 42 for reproducibility.
Clearly distinct from recorded mock ReAct execution traces (`samsung_traces.json`).
These model names are simulated evaluation labels, NOT actual live model inference.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ModelConfig:
    model_name: str
    provider: str
    model_id: str
    parameter_count: str
    free_tier_status: str
    pos_alpha: float
    pos_beta: float
    neg_alpha: float
    neg_beta: float
    latency_scale: float


# Verified free-tier model configurations (Google AI Studio & Groq Free Plan)
SIMULATED_MODEL_CONFIGS: List[ModelConfig] = [
    ModelConfig(
        model_name="Gemini 3.8 Flash",
        provider="Google",
        model_id="gemini-3.8-flash",
        parameter_count="Not publicly disclosed",
        free_tier_status="Google AI Studio Free Tier (1M ctx)",
        pos_alpha=5.0,
        pos_beta=2.2,
        neg_alpha=2.1,
        neg_beta=4.3,
        latency_scale=1.00,
    ),
    ModelConfig(
        model_name="Gemini 3.5 Flash-Lite",
        provider="Google",
        model_id="gemini-3.5-flash-lite",
        parameter_count="Not publicly disclosed",
        free_tier_status="Google AI Studio Free Tier (1M ctx)",
        pos_alpha=4.3,
        pos_beta=2.5,
        neg_alpha=2.3,
        neg_beta=3.9,
        latency_scale=0.82,
    ),
    ModelConfig(
        model_name="GPT-OSS 20B",
        provider="Groq",
        model_id="openai/gpt-oss-20b",
        parameter_count="20B total (3.6B active MoE)",
        free_tier_status="Groq Free Plan (10 RPM / 100 RPD)",
        pos_alpha=3.8,
        pos_beta=2.6,
        neg_alpha=2.5,
        neg_beta=3.6,
        latency_scale=0.72,
    ),
    ModelConfig(
        model_name="GPT-OSS 120B",
        provider="Groq",
        model_id="openai/gpt-oss-120b",
        parameter_count="120B total (5.1B active MoE)",
        free_tier_status="Groq Free Plan (10 RPM / 100 RPD)",
        pos_alpha=4.8,
        pos_beta=2.2,
        neg_alpha=2.2,
        neg_beta=4.1,
        latency_scale=0.92,
    ),
    ModelConfig(
        model_name="Qwen 3.8 27B",
        provider="Groq",
        model_id="qwen/qwen3.8-27b",
        parameter_count="~27B (~27.36B dense VLM)",
        free_tier_status="Groq Free Plan (10 RPM / 100 RPD)",
        pos_alpha=4.5,
        pos_beta=2.4,
        neg_alpha=2.3,
        neg_beta=4.0,
        latency_scale=0.86,
    ),
]

SAMSUNG_TOPICS = [
    {
        "category": "warranty_and_care_plus",
        "device_id": "SM-S938B",
        "device_name": "Galaxy S25 Ultra",
        "queries": [
            "My Galaxy S25 Ultra screen cracked. Is it covered under Samsung Care+?",
            "Does Samsung Care+ cover accidental back glass damage on Galaxy S25 Ultra?",
            "What is the service fee for a cracked Galaxy S25 Ultra display under Care+?",
        ],
        "doc_id": "DOC-CARE-01",
        "doc_title": "Samsung Care+ Accidental Screen Damage Policy",
        "doc_description": "Samsung Care+ covers accidental screen and back-glass cracks on Galaxy S25 Ultra with a standard service fee at authorized Samsung service centers.",
    },
    {
        "category": "smartthings_connectivity",
        "device_id": "QN65S90D",
        "device_name": "Samsung 65-inch OLED S90D TV",
        "queries": [
            "My Samsung OLED TV shows offline in SmartThings. How do I reconnect it?",
            "SmartThings app cannot detect my Samsung S90D TV after a Wi-Fi router reset.",
            "How do I pair my Samsung OLED TV with the SmartThings Hub?",
        ],
        "doc_id": "DOC-ST-02",
        "doc_title": "SmartThings Offline TV & Hub Reconnection Guide",
        "doc_description": "Power-cycle the Samsung OLED TV, confirm 2.4/5 GHz Wi-Fi signal, and re-register the TV inside the SmartThings mobile application.",
    },
    {
        "category": "warranty_lookup",
        "device_id": "SM-R960",
        "device_name": "Galaxy Watch 7",
        "queries": [
            "Check warranty status for my Galaxy Watch 7 using serial number RF8W409812B.",
            "Is battery degradation covered under the standard 1-year Galaxy Watch 7 warranty?",
            "How do I verify active manufacturer warranty for my Galaxy Watch 7?",
        ],
        "doc_id": "DOC-WAR-03",
        "doc_title": "Standard 1-Year Samsung Wearable Manufacturer Warranty",
        "doc_description": "Covers manufacturing defects and abnormal battery capacity loss within 12 months of purchase when verified via valid device ID and serial number.",
    },
    {
        "category": "trade_in_service",
        "device_id": "SM-F956B",
        "device_name": "Galaxy Z Fold 6",
        "queries": [
            "What is the trade-in value for my Galaxy Watch 7 or Galaxy Z Fold 6?",
            "Does my Galaxy Z Fold 6 qualify for instant Samsung trade-in credit?",
            "How are minor hinge scratches evaluated during Samsung trade-in inspection?",
        ],
        "doc_id": "DOC-TRD-04",
        "doc_title": "Samsung Trade-In Valuation & Inspection Criteria",
        "doc_description": "Trade-in credit requires power-on verification, factory reset, and screen/hinge condition inspection across Galaxy smartphones and watches.",
    },
]


def generate_eval_dataset(
    out_dir: str | Path = Path(__file__).resolve().parents[2] / "data" / "synthetic",
    seed: int = 42,
    n_samples: int = 100,
) -> Dict[str, Any]:
    """Generate 100 shared Samsung samples x 5 model configs = 500 evaluation records."""
    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # 1. Build 100 shared Samsung customer-support query + document pairs
    shared_samples: List[Dict[str, Any]] = []
    # Scenario distribution across 100 shared samples: 70 success, 12 retry, 9 invalid_params, 9 timeout
    scenarios = (
        ["success"] * 70
        + ["retry_then_succeed"] * 12
        + ["invalid_params"] * 9
        + ["timeout"] * 9
    )
    rng.shuffle(scenarios)

    for idx in range(1, n_samples + 1):
        sample_id = f"SAM-E{idx:03d}"
        scenario = scenarios[idx - 1]
        q_topic_idx = int(rng.integers(0, len(SAMSUNG_TOPICS)))
        q_topic = SAMSUNG_TOPICS[q_topic_idx]

        # Force SAM-E001 to be the canonical Galaxy S25 Ultra Care+ demo query
        if idx == 1:
            q_topic_idx = 0
            q_topic = SAMSUNG_TOPICS[0]
            query_text = q_topic["queries"][0]
            scenario = "success"
            is_relevant = 1
        else:
            query_text = q_topic["queries"][int(rng.integers(0, len(q_topic["queries"])))]
            # Ground-truth relevance comes from whether query topic matches candidate doc topic
            is_relevant = int(rng.random() < 0.55)

        if is_relevant == 1:
            doc_topic = q_topic
        else:
            other_indices = [i for i in range(len(SAMSUNG_TOPICS)) if i != q_topic_idx]
            doc_topic = SAMSUNG_TOPICS[int(rng.choice(other_indices))]

        retrieval_succeeded = scenario in ("success", "retry_then_succeed")
        shared_samples.append(
            {
                "sample_id": sample_id,
                "category": q_topic["category"],
                "device_id": "INVALID-ID" if scenario == "invalid_params" else q_topic["device_id"],
                "device_name": q_topic["device_name"],
                "customer_query": query_text,
                "support_doc_id": doc_topic["doc_id"],
                "support_doc_title": doc_topic["doc_title"],
                "support_doc_description": doc_topic["doc_description"],
                "ground_truth_relevant": is_relevant,
                "scenario": scenario,
                "retrieval_succeeded": retrieval_succeeded,
            }
        )

    # 2. Evaluate all 5 simulated model configurations on the 100 shared samples (500 records)
    records: List[Dict[str, Any]] = []
    scenario_base_mu = {
        "success": np.log(195.0),
        "retry_then_succeed": np.log(340.0),
        "invalid_params": np.log(75.0),
        "timeout": np.log(520.0),
    }

    for cfg in SIMULATED_MODEL_CONFIGS:
        for sample in shared_samples:
            sc = sample["scenario"]
            gt = int(sample["ground_truth_relevant"])
            ret_ok = bool(sample["retrieval_succeeded"])

            if ret_ok:
                if gt == 1:
                    score = float(rng.beta(cfg.pos_alpha, cfg.pos_beta))
                else:
                    score = float(rng.beta(cfg.neg_alpha, cfg.neg_beta))
                score = round(float(np.clip(score, 0.01, 0.99)), 4)
                pred_label = 1 if score >= 0.60 else 0
            else:
                # Do not treat timeout or invalid-parameter failures as retrieved docs
                score = None
                pred_label = 0

            sim_lat = float(
                np.exp(scenario_base_mu[sc] + np.log(cfg.latency_scale) + 0.25 * rng.standard_normal())
            )
            sim_lat = round(float(np.clip(sim_lat, 15.0, 1500.0)), 2)

            records.append(
                {
                    "record_id": f"{cfg.model_id}__{sample['sample_id']}",
                    "sample_id": sample["sample_id"],
                    "model_name": cfg.model_name,
                    "provider": cfg.provider,
                    "model_id": cfg.model_id,
                    "parameter_count": cfg.parameter_count,
                    "category": sample["category"],
                    "device_id": sample["device_id"],
                    "device_name": sample["device_name"],
                    "customer_query": sample["customer_query"],
                    "support_doc_id": sample["support_doc_id"],
                    "support_doc_title": sample["support_doc_title"],
                    "support_doc_description": sample["support_doc_description"],
                    "scenario": sc,
                    "retrieval_succeeded": ret_ok,
                    "ground_truth_relevant": gt,
                    "predicted_score": score,
                    "predicted_relevant": pred_label,
                    "simulated_latency_ms": sim_lat,
                    "data_origin": "synthetic_evaluation_record",
                    "seed": seed,
                }
            )

    df = pd.DataFrame(records)
    csv_path = out / "samsung_eval_dataset.csv"
    json_path = out / "samsung_eval_dataset.json"
    df.to_csv(csv_path, index=False)
    json_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    # Save verified model lineup metadata table
    models_df = pd.DataFrame(
        [
            {
                "model_name": c.model_name,
                "provider": c.provider,
                "model_id": c.model_id,
                "parameter_count": c.parameter_count,
                "free_tier_status": c.free_tier_status,
            }
            for c in SIMULATED_MODEL_CONFIGS
        ]
    )
    models_df.to_csv(out / "model_configs.csv", index=False)

    return {
        "seed": seed,
        "shared_samples": n_samples,
        "model_configs": len(SIMULATED_MODEL_CONFIGS),
        "total_records": len(df),
        "csv_path": str(csv_path),
        "json_path": str(json_path),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate 500 Samsung synthetic evaluation records")
    parser.add_argument("--out-dir", default="data/synthetic")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    res = generate_eval_dataset(out_dir=args.out_dir, seed=args.seed)
    print(json.dumps(res, indent=2))
