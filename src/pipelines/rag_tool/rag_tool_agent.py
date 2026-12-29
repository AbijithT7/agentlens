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

DOCUMENTS_DIR = Path(__file__).resolve().parents[3] / "data" / "documents"


class LocalPolicyRetriever(BaseRetriever):
    """TF-IDF character n-gram retriever over local policy documents."""

    documents_dir: Path = DOCUMENTS_DIR
    top_k: int = 2
    irrelevant_mode: bool = False

    def _load_documents(self) -> List[Document]:
        docs: List[Document] = []
        paths = sorted(
            list(self.documents_dir.glob("*.txt"))
            + list(self.documents_dir.glob("*.md"))
        )
        chunk_size = 400
        overlap = 50
        for path in paths:
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            if len(text) <= chunk_size:
                docs.append(
                    Document(
                        page_content=text,
                        metadata={"id": path.stem, "source": str(path.name)},
                    )
                )
            else:
                start = 0
                idx = 0
                while start < len(text):
                    chunk = text[start : start + chunk_size]
                    docs.append(
                        Document(
                            page_content=chunk,
                            metadata={
                                "id": f"{path.stem}#chunk_{idx}",
                                "source": str(path.name),
                            },
                        )
                    )
                    start += chunk_size - overlap
                    idx += 1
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

        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        corpus = [doc.page_content for doc in docs] + [query]
        matrix = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(
            corpus
        )
        sims = cosine_similarity(matrix[-1:], matrix[:-1]).flatten()

        scored: List[tuple[float, Document]] = []
        for doc, sim in zip(docs, sims):
            score = round(float(sim), 4)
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
    docs_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the RAG + Tool airline support pipeline."""
    llm = model or get_chat_model(
        provider="mock", mock_responses=default_rag_mock_responses()
    )
    if hasattr(llm, "bind_tools") and llm._llm_type != "deterministic-mock-chat":
        llm = llm.bind_tools([lookup_booking])

    retriever = LocalPolicyRetriever(
        documents_dir=Path(docs_dir) if docs_dir else DOCUMENTS_DIR,
        irrelevant_mode=irrelevant_retrieval,
    )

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
    import argparse
    from src.pipelines.react.instrumentation.sdk_adapter import OTelSDKAdapter

    parser = argparse.ArgumentParser(description="Run AgentLens RAG + Tool Pipeline")
    parser.add_argument("--provider", default="mock", help="mock | gemini | groq | ollama")
    parser.add_argument("--model", default=None, help="Model name (e.g. gemini-3.5-flash-lite)")
    parser.add_argument(
        "--irrelevant-retrieval",
        action="store_true",
        help="Trigger deterministic irrelevant retrieval failure scenario",
    )
    parser.add_argument(
        "--export-db",
        action="store_true",
        help="Export spans to the dashboard SQLite database",
    )
    parser.add_argument(
        "--docs-dir",
        default=None,
        help="Optional folder of .txt/.md files for dynamic RAG retrieval",
    )
    parser.add_argument(
        "--query",
        default=(
            "I want to reschedule my flight from Chennai to Delhi. "
            "Can you check my booking BK101 and tell me the rescheduling policy?"
        ),
    )
    args = parser.parse_args()

    sdk = OTelSDKAdapter() if args.export_db else InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name=f"rag_tool_{args.provider}")
    llm = (
        get_chat_model(provider="mock", mock_responses=default_rag_mock_responses())
        if args.provider == "mock"
        else get_chat_model(provider=args.provider, model_name=args.model)
    )
    result = run_rag_tool_pipeline(
        query=args.query,
        model=llm,
        callbacks=[handler],
        irrelevant_retrieval=args.irrelevant_retrieval,
        docs_dir=args.docs_dir,
    )
    print("Response:", result["response"])
    print("Retrieved Docs:", result["retrieved_docs"])
    if not args.export_db:
        print("\nCaptured Spans:")
        print(sdk.export_json(handler.last_trace_id))
    else:
        print("Exported trace to dashboard SQLite database")
