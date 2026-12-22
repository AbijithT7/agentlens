"""LangChain RAG + Tool reference pipeline for AgentLens.

Combines:
1. Local policy document retrieval (`LocalPolicyRetriever`).
2. Booking lookup tool execution (`lookup_booking`).
3. LLM reasoning and final response generation.
4. Auto-instrumentation via `AgentLensCallbackHandler`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from langchain_core.callbacks import BaseCallbackHandler, CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableConfig, RunnableLambda

from src.pipelines.react.instrumentation.langchain_handler import AgentLensCallbackHandler
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.react.model_config import get_chat_model
from src.pipelines.react.tools import lookup_booking

DOCUMENTS_DIR = Path(__file__).parent / "documents"


class LocalPolicyRetriever(BaseRetriever):
    """Lightweight keyword-based retriever over local airline policy documents."""

    documents_dir: Path = DOCUMENTS_DIR
    top_k: int = 2
    irrelevant_mode: bool = False

    def _load_documents(self) -> List[Document]:
        docs: List[Document] = []
        for path in sorted(self.documents_dir.glob("*.txt")):
            docs.append(
                Document(
                    page_content=path.read_text(encoding="utf-8").strip(),
                    metadata={"id": path.stem, "source": str(path.name)},
                )
            )
        return docs

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> List[Document]:
        docs = self._load_documents()
        if self.irrelevant_mode:
            # Deterministic failure scenario: return lowest-scoring / unrelated doc
            baggage = [d for d in docs if d.metadata.get("id") == "baggage_policy"]
            chosen = baggage[:1] if baggage else docs[:1]
            for d in chosen:
                d.metadata["score"] = 0.05
            return chosen

        query_terms = {t.lower().strip("?.,!") for t in query.split() if len(t) > 2}
        scored: List[tuple[float, Document]] = []
        for doc in docs:
            text_terms = set(doc.page_content.lower().split())
            overlap = len(query_terms & text_terms)
            score = round(overlap / max(len(query_terms), 1), 3)
            doc.metadata["score"] = score
            scored.append((score, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [doc for _, doc in scored[: self.top_k]]


def default_rag_mock_responses() -> List[AIMessage]:
    """Scripted responses for offline/mock RAG + tool demonstration."""
    return [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "lookup_booking",
                    "args": {"booking_id": "BK101"},
                    "id": "call_bk101_rag",
                }
            ],
        ),
        AIMessage(
            content=(
                "Based on our Flight Rescheduling Policy, Economy Flex tickets "
                "(booking BK101, Chennai to Delhi) can be rescheduled up to 24 hours "
                "before departure with zero change fee."
            )
        ),
    ]


def run_rag_tool_pipeline(
    query: str,
    model: Optional[BaseChatModel] = None,
    callbacks: Optional[List[BaseCallbackHandler]] = None,
    irrelevant_retrieval: bool = False,
) -> Dict[str, Any]:
    """Run the RAG + Tool airline support pipeline."""
    llm = model or get_chat_model(
        provider="mock", mock_responses=default_rag_mock_responses()
    )
    if hasattr(llm, "bind_tools") and llm._llm_type != "deterministic-mock-chat":
        llm = llm.bind_tools([lookup_booking])

    retriever = LocalPolicyRetriever(irrelevant_mode=irrelevant_retrieval)

    def _rag_step(state: Dict[str, Any], config: RunnableConfig) -> Dict[str, Any]:
        docs = retriever.invoke(state["query"], config=config)
        context = "\n\n".join(d.page_content for d in docs)

        messages = [
            SystemMessage(
                content=(
                    "You are an airline support assistant. Use the retrieved policy "
                    "context and lookup_booking tool to answer accurately.\n\n"
                    f"Policy Context:\n{context}"
                )
            ),
            HumanMessage(content=state["query"]),
        ]

        ai_msg: AIMessage = llm.invoke(messages, config=config)
        messages.append(ai_msg)

        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        for call in tool_calls:
            if call["name"] == "lookup_booking":
                tool_out = lookup_booking.invoke(call.get("args", {}), config=config)
                messages.append(
                    ToolMessage(
                        content=str(tool_out),
                        tool_call_id=call.get("id", "lookup_booking"),
                    )
                )

        if tool_calls:
            final_msg: AIMessage = llm.invoke(messages, config=config)
            messages.append(final_msg)
            return {
                "response": final_msg.content,
                "retrieved_docs": [d.metadata.get("id") for d in docs],
            }

        return {
            "response": ai_msg.content,
            "retrieved_docs": [d.metadata.get("id") for d in docs],
        }

    chain = RunnableLambda(_rag_step).with_config({"run_name": "AirlineRAGToolAgent"})
    return chain.invoke({"query": query}, config={"callbacks": callbacks or []})


if __name__ == "__main__":
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="rag_tool_airline_support")
    result = run_rag_tool_pipeline(
        query=(
            "I want to reschedule my flight from Chennai to Delhi. "
            "Can you check my booking BK101 and tell me the rescheduling policy?"
        ),
        callbacks=[handler],
    )
    print("Response:", result["response"])
    print("Retrieved Docs:", result["retrieved_docs"])
    print("\nCaptured Spans:")
    print(sdk.export_json(handler.last_trace_id))
