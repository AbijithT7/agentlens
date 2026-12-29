"""LangChain ReAct-style airline customer-support reference pipeline.

Demonstrates:
1. Accepting a customer query.
2. Calling an LLM to decide whether a tool is needed.
3. Invoking the booking lookup tool (with optional deterministic retries).
4. Observing the tool result and generating a final response.
5. Auto-instrumenting the entire execution via AgentLensCallbackHandler.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda

from src.pipelines.react.instrumentation.langchain_handler import AgentLensCallbackHandler
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.react.model_config import get_chat_model
from src.pipelines.react.samsung_tools import retrieve_samsung_policy
from src.pipelines.react.tools import lookup_booking, reschedule_flight

SYSTEM_PROMPT = (
    "You are an airline customer-support assistant. "
    "Use the lookup_booking tool to check booking details before answering "
    "questions about flights or rescheduling."
)

TOOLS = {
    "lookup_booking": lookup_booking,
    "reschedule_flight": reschedule_flight,
    "retrieve_samsung_policy": retrieve_samsung_policy,
}


def default_mock_responses() -> List[AIMessage]:
    """Scripted responses for offline/mock demonstration."""
    return [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "lookup_booking",
                    "args": {"booking_id": "BK101"},
                    "id": "call_bk101",
                }
            ],
        ),
        AIMessage(
            content=(
                "I checked your booking BK101 (Chennai to Delhi on flight AL-204, "
                "2026-12-20, Economy Flex). You can reschedule to another date "
                "with zero change fee up to 24 hours before departure."
            )
        ),
    ]


def run_react_pipeline(
    query: str,
    model: Optional[BaseChatModel] = None,
    callbacks: Optional[List[BaseCallbackHandler]] = None,
    max_tool_retries: int = 0,
    max_steps: int = 4,
) -> Dict[str, Any]:
    """Run the ReAct airline support pipeline with LangChain callbacks."""
    llm = model or get_chat_model(
        provider="mock", mock_responses=default_mock_responses()
    )
    if hasattr(llm, "bind_tools") and llm._llm_type != "deterministic-mock-chat":
        llm = llm.bind_tools(list(TOOLS.values()))

    def _agent_step(state: Dict[str, Any], config: RunnableConfig) -> Dict[str, Any]:
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=state["query"]),
        ]

        for _ in range(max_steps):
            ai_msg: AIMessage = llm.invoke(messages, config=config)
            messages.append(ai_msg)

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                return {"response": ai_msg.content, "messages": messages}

            for call in tool_calls:
                tool_name = call["name"]
                tool_args = call.get("args", {})
                tool_fn = TOOLS.get(tool_name)
                if tool_fn is None:
                    raise ValueError(f"Unknown tool requested: {tool_name}")

                last_err: Optional[BaseException] = None
                tool_output: Optional[str] = None
                for attempt in range(1, max_tool_retries + 2):
                    attempt_config: RunnableConfig = {
                        **config,
                        "metadata": {
                            **(config.get("metadata") or {}),
                            "attempt": attempt,
                        },
                    }
                    try:
                        tool_output = tool_fn.invoke(tool_args, config=attempt_config)
                        last_err = None
                        break
                    except (RuntimeError, TimeoutError) as exc:
                        last_err = exc
                        if attempt > max_tool_retries:
                            raise

                if last_err is not None:
                    raise last_err

                messages.append(
                    ToolMessage(
                        content=str(tool_output),
                        tool_call_id=call.get("id", tool_name),
                    )
                )

        return {"response": messages[-1].content, "messages": messages}

    chain = RunnableLambda(_agent_step).with_config({"run_name": "AirlineReActAgent"})
    return chain.invoke({"query": query}, config={"callbacks": callbacks or []})


if __name__ == "__main__":
    import argparse
    from src.pipelines.react.instrumentation.sdk_adapter import OTelSDKAdapter
    from src.pipelines.react.tools import set_failure_mode

    parser = argparse.ArgumentParser(description="Run AgentLens ReAct Pipeline")
    parser.add_argument("--provider", default="mock", help="mock | gemini | groq | ollama")
    parser.add_argument("--model", default=None, help="Model name (e.g. gemini-3.5-flash-lite)")
    parser.add_argument(
        "--failure-mode",
        default="success",
        choices=["success", "invalid_params", "timeout", "retry_then_succeed"],
        help="Deterministic failure scenario",
    )
    parser.add_argument(
        "--export-db",
        action="store_true",
        help="Export spans to the dashboard SQLite database",
    )
    parser.add_argument(
        "--query",
        default=(
            "I want to reschedule my flight from Chennai to Delhi. "
            "Can you check my booking BK101 and tell me my options?"
        ),
    )
    args = parser.parse_args()

    set_failure_mode(args.failure_mode)
    sdk = OTelSDKAdapter() if args.export_db else InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(
        sdk=sdk, trace_name=f"react_{args.provider}_{args.failure_mode}"
    )
    llm = (
        get_chat_model(provider="mock", mock_responses=default_mock_responses())
        if args.provider == "mock"
        else get_chat_model(provider=args.provider, model_name=args.model)
    )
    result = run_react_pipeline(
        query=args.query,
        model=llm,
        callbacks=[handler],
        max_tool_retries=1 if args.failure_mode == "retry_then_succeed" else 0,
    )
    print("Response:", result["response"])
    if not args.export_db:
        print("\nCaptured Spans:")
        print(sdk.export_json(handler.last_trace_id))
    else:
        print("Exported trace to dashboard SQLite database")
