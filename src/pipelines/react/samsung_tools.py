"""Samsung customer-support tool wrapper for the ReAct demonstration.

Provides `lookup_samsung_device` without breaking Prashant's existing
`lookup_booking` airline tool or unit tests.
"""

from __future__ import annotations

import json
import time
from typing import Dict

from langchain_core.tools import tool

from src.pipelines.react.tools import get_failure_config

SAMSUNG_DEVICE_CATALOG: Dict[str, Dict[str, str]] = {
    "SM-S938B": {
        "device_id": "SM-S938B",
        "product": "Galaxy S25 Ultra",
        "serial": "R58X901234A",
        "warranty_status": "ACTIVE",
        "samsung_care_plus": "YES (Screen repair covered with standard Care+ service fee)",
        "smartthings_hub": "Connected",
    },
    "SM-R960": {
        "device_id": "SM-R960",
        "product": "Galaxy Watch 7",
        "serial": "RF8W409812B",
        "warranty_status": "ACTIVE",
        "samsung_care_plus": "NO",
        "smartthings_hub": "Connected",
    },
    "QN65S90D": {
        "device_id": "QN65S90D",
        "product": "Samsung 65-inch OLED S90D TV",
        "serial": "09TV881234Z",
        "warranty_status": "EXPIRED",
        "samsung_care_plus": "YES",
        "smartthings_hub": "Offline",
    },
}


@tool
def lookup_samsung_device(device_id: str) -> str:
    """Look up Samsung device warranty, Care+, and SmartThings status by device_id."""
    cfg = get_failure_config()
    cfg.attempt_count += 1
    mode = cfg.mode

    if mode == "invalid_params":
        raise ValueError(
            f"Invalid Samsung device_id '{device_id}': expected model code such as SM-S938B."
        )

    if mode == "timeout":
        time.sleep(0.05)
        raise TimeoutError(
            f"Samsung Care+ device service timed out while looking up '{device_id}'."
        )

    if mode == "retry_then_succeed" and cfg.attempt_count == 1:
        time.sleep(0.015)
        raise RuntimeError(
            "Transient SmartThings lookup error on attempt 1 (retryable)."
        )

    device = SAMSUNG_DEVICE_CATALOG.get(device_id.strip().upper())
    if device is None:
        raise ValueError(f"Samsung device '{device_id}' not found.")

    return json.dumps(device)


SAMSUNG_POLICY_DOCS: Dict[str, str] = {
    "DOC-CARE-01": (
        "Samsung Care+ covers accidental screen damage with a service fee of "
        "INR 2,500 for Galaxy S-series flagship devices."
    ),
    "DOC-ST-02": (
        "SmartThings TV Offline: Power cycle the TV for 30 seconds, ensure "
        "2.4GHz/5GHz Wi-Fi is active, and re-add via the SmartThings app."
    ),
    "DOC-WARR-03": (
        "Standard Samsung manufacturer warranty covers hardware defects for "
        "12 months from purchase; physical damage is excluded."
    ),
    "DOC-TRADE-04": (
        "Samsung Trade-In evaluates Galaxy Watch and phone condition at pickup; "
        "cracked screens reduce trade-in value by up to 40%."
    ),
}


@tool
def retrieve_samsung_policy(query: str) -> str:
    """Retrieve the most relevant Samsung support policy document for a query."""
    q_terms = {t.lower().strip("?.,!") for t in query.split() if len(t) > 2}
    best_id = "DOC-WARR-03"
    best_score = -1.0

    for doc_id, text in SAMSUNG_POLICY_DOCS.items():
        d_terms = set(text.lower().split())
        score = round(len(q_terms & d_terms) / max(len(q_terms), 1), 3)
        if score > best_score:
            best_score = score
            best_id = doc_id

    return json.dumps(
        {
            "doc_id": best_id,
            "relevance_score": best_score,
            "content": SAMSUNG_POLICY_DOCS[best_id],
        }
    )
