"""AgentLens instrumentation package."""

from typing import Optional

from .langchain_handler import AgentLensCallbackHandler
from .sdk_adapter import (
    AgentLensSDKProtocol,
    InMemorySDKAdapter,
    OTelSDKAdapter,
    SpanRecord,
)


def instrument_langchain(
    exporter: Optional[str] = None,
    trace_name: str = "langchain_execution",
    capture_io: bool = False,
) -> AgentLensCallbackHandler:
    """One-line helper to instrument any LangChain pipeline with AgentLens."""
    sdk = OTelSDKAdapter(exporter=exporter)
    return AgentLensCallbackHandler(
        sdk=sdk, trace_name=trace_name, capture_io=capture_io
    )


__all__ = [
    "AgentLensCallbackHandler",
    "AgentLensSDKProtocol",
    "InMemorySDKAdapter",
    "OTelSDKAdapter",
    "SpanRecord",
    "instrument_langchain",
]
