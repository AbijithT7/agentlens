"""Generate Samsung customer-support dataset and recorded mock ReAct traces.

Reuses Prashant's `AgentLensCallbackHandler`, `InMemorySDKAdapter`, and
`DeterministicMockChatModel` with the Samsung `lookup_samsung_device` tool wrapper.

Produces:
1. `data/traces/samsung_dataset.json`
2. `data/traces/samsung_traces.json`
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.pipelines.react.instrumentation.langchain_handler import AgentLensCallbackHandler
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.react.model_config import get_chat_model
from src.pipelines.react.tools import set_failure_mode
from src.pipelines.react.samsung_tools import SAMSUNG_DEVICE_CATALOG, lookup_samsung_device


DATA_DIR = REPO_ROOT / "data" / "traces"

SUPPORT_DOCUMENTS: List[Dict[str, str]] = [
    {
        "doc_id": "DOC-CARE-01",
        "topic": "warranty_and_care_plus",
        "title": "Samsung Care+ Accidental Screen Damage Policy",
        "description": "Samsung Care+ covers accidental screen cracks on Galaxy S25 Ultra with a nominal service fee and same-day authorized service center repair.",
    },
    {
        "doc_id": "DOC-ST-02",
        "topic": "smartthings_connectivity",
        "title": "SmartThings Offline TV & Hub Reconnection Guide",
        "description": "Power-cycle the Samsung OLED TV for 30 seconds, verify 2.4/5 GHz Wi-Fi connectivity, and re-bind the device inside the SmartThings mobile app.",
    },
    {
        "doc_id": "DOC-WAR-03",
        "topic": "warranty_lookup",
        "title": "Standard 1-Year Samsung Device Manufacturer Warranty",
        "description": "Verify warranty coverage using the valid model code (e.g., SM-S938B or SM-R960) and serial number; standard warranty excludes physical screen damage.",
    },
    {
        "doc_id": "DOC-TRD-04",
        "topic": "trade_in_service",
        "title": "Samsung Trade-In Valuation & Eligibility Rules",
        "description": "Galaxy Watch and Galaxy smartphone trade-in estimates depend on screen condition, battery health, and valid serial verification.",
    },
]

SAMSUNG_QUERIES: List[Dict[str, str]] = [
    {
        "query_id": "SAM-001",
        "category": "warranty_and_care_plus",
        "device_id": "SM-S938B",
        "query": "My Galaxy S25 Ultra screen cracked. Is it covered under Samsung Care+?",
        "expected_doc_id": "DOC-CARE-01",
        "scenario": "success",
        "mock_final_answer": "Yes. Your Galaxy S25 Ultra (SM-S938B) has active Samsung Care+, so cracked screen repair is covered with the standard Care+ service fee.",
    },
    {
        "query_id": "SAM-002",
        "category": "smartthings_connectivity",
        "device_id": "QN65S90D",
        "query": "My Samsung OLED TV shows offline in SmartThings. How do I reconnect it?",
        "expected_doc_id": "DOC-ST-02",
        "scenario": "retry_then_succeed",
        "mock_final_answer": "Your 65-inch OLED S90D TV (QN65S90D) shows Offline in SmartThings. Please power-cycle the TV and re-link Wi-Fi in the SmartThings app.",
    },
    {
        "query_id": "SAM-003",
        "category": "warranty_lookup",
        "device_id": "INVALID-ID",
        "query": "Check warranty status for my Galaxy Watch.",
        "expected_doc_id": "DOC-WAR-03",
        "scenario": "invalid_params",
        "mock_final_answer": "Error: Invalid device ID format.",
    },
    {
        "query_id": "SAM-004",
        "category": "trade_in_service",
        "device_id": "SM-R960",
        "query": "What is the trade-in value for my Galaxy Watch 7?",
        "expected_doc_id": "DOC-TRD-04",
        "scenario": "timeout",
        "mock_final_answer": "Error: Device lookup timed out.",
    },
]


def _run_samsung_react(
    query: str,
    device_id: str,
    query_id: str,
    final_answer: str,
    callbacks: List[AgentLensCallbackHandler],
    max_tool_retries: int = 0,
) -> Dict[str, Any]:
    mock_llm = get_chat_model(
        provider="mock",
        mock_responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "lookup_samsung_device",
                        "args": {"device_id": device_id},
                        "id": f"call_{query_id}",
                    }
                ],
            ),
            AIMessage(content=final_answer),
        ],
    )

    def _step(state: Dict[str, Any], config: RunnableConfig) -> Dict[str, Any]:
        messages = [
            SystemMessage(content="You are a Samsung customer-support assistant. Use lookup_samsung_device before answering."),
            HumanMessage(content=state["query"]),
        ]
        for _ in range(3):
            ai_msg: AIMessage = mock_llm.invoke(messages, config=config)
            messages.append(ai_msg)
            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                return {"response": ai_msg.content}
            for call in tool_calls:
                tool_output = None
                for attempt in range(1, max_tool_retries + 2):
                    attempt_cfg: RunnableConfig = {
                        **config,
                        "metadata": {**(config.get("metadata") or {}), "attempt": attempt},
                    }
                    try:
                        tool_output = lookup_samsung_device.invoke(call["args"], config=attempt_cfg)
                        break
                    except (RuntimeError, TimeoutError):
                        if attempt > max_tool_retries:
                            raise
                messages.append(ToolMessage(content=str(tool_output), tool_call_id=call["id"]))
        return {"response": messages[-1].content}

    chain = RunnableLambda(_step).with_config({"run_name": f"SamsungSupportReAct_{query_id}"})
    return chain.invoke({"query": query}, config={"callbacks": callbacks})


def generate_all(out_dir: Path = DATA_DIR) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    dataset = {
        "ecosystem": "Samsung",
        "data_origin": "mock_react_input_catalog",
        "devices": SAMSUNG_DEVICE_CATALOG,
        "support_documents": SUPPORT_DOCUMENTS,
        "queries": SAMSUNG_QUERIES,
    }
    dataset_path = out_dir / "samsung_dataset.json"
    dataset_path.write_text(json.dumps(dataset, indent=2), encoding="utf-8")

    sdk = InMemorySDKAdapter()
    all_spans: List[Dict[str, Any]] = []

    for item in SAMSUNG_QUERIES:
        scenario = item["scenario"]
        set_failure_mode(scenario)  # type: ignore[arg-type]
        handler = AgentLensCallbackHandler(sdk=sdk, trace_name=f"samsung_{item['query_id']}")
        try:
            _run_samsung_react(
                query=item["query"],
                device_id=item["device_id"],
                query_id=item["query_id"],
                final_answer=item["mock_final_answer"],
                callbacks=[handler],
                max_tool_retries=1 if scenario == "retry_then_succeed" else 0,
            )
        except Exception:
            pass

        spans = json.loads(sdk.export_json(handler.last_trace_id))
        for sp in spans:
            sp["query_id"] = item["query_id"]
            sp["scenario"] = scenario
            sp["data_origin"] = "recorded_mock_react_trace"
        all_spans.extend(spans)

    traces_path = out_dir / "samsung_traces.json"
    traces_path.write_text(json.dumps(all_spans, indent=2), encoding="utf-8")
    print(f"Generated {dataset_path} ({len(SAMSUNG_QUERIES)} queries, {len(SUPPORT_DOCUMENTS)} docs)")
    print(f"Generated {traces_path} ({len(all_spans)} recorded mock ReAct spans)")
    return {"dataset_path": str(dataset_path), "traces_path": str(traces_path), "span_count": len(all_spans)}


if __name__ == "__main__":
    generate_all()
