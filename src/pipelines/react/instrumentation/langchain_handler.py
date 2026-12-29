"""LangChain callback handler for AgentLens auto-instrumentation.

Translates LangChain lifecycle events (LLM, Tool, Retriever, Chain/Agent)
into span lifecycle calls on `AgentLensSDKProtocol`.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.documents import Document
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult

from .sdk_adapter import (
    AgentLensSDKProtocol,
    InMemorySDKAdapter,
)


class AgentLensCallbackHandler(BaseCallbackHandler):
    """Callback handler that captures LangChain execution as AgentLens spans."""

    def __init__(
        self,
        sdk: Optional[AgentLensSDKProtocol] = None,
        trace_name: str = "langchain_execution",
        capture_io: bool = False,
    ) -> None:
        super().__init__()
        self.sdk: AgentLensSDKProtocol = sdk or InMemorySDKAdapter()
        self.trace_name = trace_name
        self.capture_io = capture_io

        # Maps LangChain run_id (str) -> (trace_id, span_id)
        self._run_spans: Dict[str, tuple[str, str]] = {}
        self._run_models: Dict[str, str] = {}
        self._root_run_id: Optional[str] = None
        self.last_trace_id: Optional[str] = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _start_span_for_run(
        self,
        run_id: UUID,
        parent_run_id: Optional[UUID],
        name: str,
        kind: str,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> None:
        run_key = str(run_id)
        parent_key = str(parent_run_id) if parent_run_id else None

        if parent_key and parent_key in self._run_spans:
            trace_id, parent_span_id = self._run_spans[parent_key]
        else:
            trace_id = self.sdk.start_trace(
                name=self.trace_name,
                attributes={"root_run_id": run_key},
            )
            parent_span_id = None
            self._root_run_id = run_key
            self.last_trace_id = trace_id

        attrs = dict(attributes or {})
        attrs["langchain.run_id"] = run_key
        if parent_key:
            attrs["langchain.parent_run_id"] = parent_key

        span_id = self.sdk.start_span(
            name=name,
            kind=kind,
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            attributes=attrs,
        )
        self._run_spans[run_key] = (trace_id, span_id)

    def _end_span_for_run(
        self,
        run_id: UUID,
        status: str = "OK",
        attributes: Optional[Dict[str, Any]] = None,
        error: Optional[BaseException] = None,
    ) -> None:
        run_key = str(run_id)
        entry = self._run_spans.pop(run_key, None)
        if entry is None:
            return
        trace_id, span_id = entry
        self.sdk.end_span(
            span_id=span_id,
            status=status,
            attributes=attributes,
            error=error,
        )
        if run_key == self._root_run_id:
            self.sdk.end_trace(trace_id=trace_id, status=status, error=error)
            if hasattr(self.sdk, "resolve_trace_id"):
                self.last_trace_id = self.sdk.resolve_trace_id(trace_id)
            self._root_run_id = None

    @staticmethod
    def _extract_model_name(
        serialized: Dict[str, Any], kwargs: Dict[str, Any]
    ) -> Optional[str]:
        inv_params = kwargs.get("invocation_params") or {}
        if isinstance(inv_params, dict):
            for key in ("model", "model_name"):
                if inv_params.get(key):
                    return str(inv_params[key])
        ser_kwargs = serialized.get("kwargs") or {}
        if isinstance(ser_kwargs, dict):
            for key in ("model", "model_name"):
                if ser_kwargs.get(key):
                    return str(ser_kwargs[key])
        ser_id = serialized.get("id")
        if isinstance(ser_id, list) and ser_id:
            return str(ser_id[-1])
        return None

    @staticmethod
    def _extract_provider_name(
        serialized: Dict[str, Any], kwargs: Dict[str, Any], model_name: Optional[str]
    ) -> Optional[str]:
        ser_id = serialized.get("id")
        joined = " ".join(str(x).lower() for x in ser_id) if isinstance(ser_id, list) else ""
        if "google" in joined or "gemini" in joined:
            return "gemini"
        if "groq" in joined:
            return "groq"
        if "ollama" in joined:
            return "ollama"
        if "mock" in joined:
            return "mock"
        if model_name:
            lower = model_name.lower()
            if "gemini" in lower:
                return "gemini"
            if "qwen" in lower or "gpt-oss" in lower or "llama" in lower:
                return "groq"
            if "mock" in lower:
                return "mock"
        return None

    @staticmethod
    def _extract_token_usage(response: LLMResult) -> Dict[str, int]:
        usage: Dict[str, int] = {}
        if response.llm_output and isinstance(response.llm_output, dict):
            token_usage = response.llm_output.get("token_usage") or response.llm_output.get(
                "usage"
            )
            if isinstance(token_usage, dict):
                for src, dst in (
                    ("prompt_tokens", "llm.input_tokens"),
                    ("input_tokens", "llm.input_tokens"),
                    ("completion_tokens", "llm.output_tokens"),
                    ("output_tokens", "llm.output_tokens"),
                    ("total_tokens", "llm.total_tokens"),
                ):
                    if src in token_usage and token_usage[src] is not None:
                        usage[dst] = int(token_usage[src])
        if not usage and response.generations:
            for gen_list in response.generations:
                for gen in gen_list:
                    msg = getattr(gen, "message", None)
                    meta = getattr(msg, "usage_metadata", None) if msg else None
                    if isinstance(meta, dict):
                        if meta.get("input_tokens") is not None:
                            usage["llm.input_tokens"] = int(meta["input_tokens"])
                        if meta.get("output_tokens") is not None:
                            usage["llm.output_tokens"] = int(meta["output_tokens"])
                        if meta.get("total_tokens") is not None:
                            usage["llm.total_tokens"] = int(meta["total_tokens"])
                        break
                if usage:
                    break
        return usage

    # ------------------------------------------------------------------
    # Chain / Agent callbacks
    # ------------------------------------------------------------------

    def on_chain_start(
        self,
        serialized: Dict[str, Any],
        inputs: Dict[str, Any],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> None:
        name = (serialized or {}).get("name") or (
            (serialized or {}).get("id", ["chain"])[-1]
            if isinstance((serialized or {}).get("id"), list)
            else "chain"
        )
        kind = "agent" if parent_run_id is None else "chain"
        attrs: Dict[str, Any] = {}
        if tags:
            attrs["langchain.tags"] = tags
        if self.capture_io and inputs is not None:
            attrs["chain.input_keys"] = list(inputs.keys()) if isinstance(inputs, dict) else []
        self._start_span_for_run(run_id, parent_run_id, str(name), kind, attrs)

    def on_chain_end(
        self,
        outputs: Dict[str, Any],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._end_span_for_run(run_id, status="OK")

    def on_chain_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._end_span_for_run(run_id, status="ERROR", error=error)

    # ------------------------------------------------------------------
    # LLM / ChatModel callbacks
    # ------------------------------------------------------------------

    def on_llm_start(
        self,
        serialized: Dict[str, Any],
        prompts: List[str],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        model_name = self._extract_model_name(serialized or {}, kwargs)
        provider_name = self._extract_provider_name(serialized or {}, kwargs, model_name)
        attrs: Dict[str, Any] = {"llm.prompt_count": len(prompts)}
        if model_name:
            attrs["llm.model"] = model_name
            attrs["agentlens.model.name"] = model_name
            self._run_models[str(run_id)] = model_name
        if provider_name:
            attrs["agentlens.model.provider"] = provider_name
        self._start_span_for_run(
            run_id, parent_run_id, model_name or "llm_call", "llm", attrs
        )

    def on_chat_model_start(
        self,
        serialized: Dict[str, Any],
        messages: List[List[BaseMessage]],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        model_name = self._extract_model_name(serialized or {}, kwargs)
        provider_name = self._extract_provider_name(serialized or {}, kwargs, model_name)
        attrs: Dict[str, Any] = {"llm.message_batches": len(messages)}
        if model_name:
            attrs["llm.model"] = model_name
            attrs["agentlens.model.name"] = model_name
            self._run_models[str(run_id)] = model_name
        if provider_name:
            attrs["agentlens.model.provider"] = provider_name
        self._start_span_for_run(
            run_id, parent_run_id, model_name or "chat_model_call", "llm", attrs
        )

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        attrs: Dict[str, Any] = dict(self._extract_token_usage(response))
        if "llm.input_tokens" in attrs:
            attrs["agentlens.tokens.input"] = attrs["llm.input_tokens"]
        if "llm.output_tokens" in attrs:
            attrs["agentlens.tokens.output"] = attrs["llm.output_tokens"]
        model_name = self._run_models.pop(str(run_id), None)
        if (
            model_name
            and "llm.input_tokens" in attrs
            and "llm.output_tokens" in attrs
        ):
            try:
                try:
                    from agentlens.pricing import compute_llm_cost_usd, has_known_pricing
                except ImportError:
                    from src.sdk.agentlens.pricing import (
                        compute_llm_cost_usd,
                        has_known_pricing,
                    )

                if has_known_pricing(model_name):
                    attrs["agentlens.cost.usd"] = compute_llm_cost_usd(
                        model_name, attrs["llm.input_tokens"], attrs["llm.output_tokens"]
                    )
            except Exception:
                pass
        self._end_span_for_run(run_id, status="OK", attributes=attrs)

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._end_span_for_run(run_id, status="ERROR", error=error)

    # ------------------------------------------------------------------
    # Tool callbacks
    # ------------------------------------------------------------------

    def on_tool_start(
        self,
        serialized: Dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> None:
        tool_name = (serialized or {}).get("name") or "tool"
        attrs: Dict[str, Any] = {"tool.name": tool_name}
        if metadata and "attempt" in metadata:
            attrs["tool.attempt"] = metadata["attempt"]
        if self.capture_io:
            attrs["tool.input"] = input_str[:200]
        self._start_span_for_run(run_id, parent_run_id, str(tool_name), "tool", attrs)

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        attrs: Dict[str, Any] = {}
        if self.capture_io and output is not None:
            attrs["tool.output"] = str(output)[:200]
        self._end_span_for_run(run_id, status="OK", attributes=attrs)

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._end_span_for_run(run_id, status="ERROR", error=error)

    # ------------------------------------------------------------------
    # Retriever callbacks
    # ------------------------------------------------------------------

    def on_retriever_start(
        self,
        serialized: Dict[str, Any],
        query: str,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        name = (serialized or {}).get("name") or "retriever"
        attrs: Dict[str, Any] = {"retriever.query_length": len(query)}
        if self.capture_io:
            attrs["retriever.query"] = query[:200]
        self._start_span_for_run(run_id, parent_run_id, str(name), "retriever", attrs)

    def on_retriever_end(
        self,
        documents: Sequence[Document],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        doc_ids: List[str] = []
        scores: List[float] = []
        for idx, doc in enumerate(documents):
            meta = doc.metadata or {}
            doc_id = meta.get("id") or meta.get("source") or f"doc_{idx}"
            doc_ids.append(str(doc_id))
            if "score" in meta and meta["score"] is not None:
                scores.append(float(meta["score"]))

        attrs: Dict[str, Any] = {
            "retriever.doc_count": len(documents),
            "retriever.doc_ids": doc_ids,
        }
        if scores:
            attrs["retriever.scores"] = scores
        self._end_span_for_run(run_id, status="OK", attributes=attrs)

    def on_retriever_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._end_span_for_run(run_id, status="ERROR", error=error)
