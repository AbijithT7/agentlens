"""OpenTelemetry Collector configuration loader & verifier."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COLLECTOR_YAML = PROJECT_ROOT / "config" / "otel" / "otel-collector.yaml"


def verify_collector_config(yaml_path: Path = DEFAULT_COLLECTOR_YAML) -> Dict[str, Any]:
    """Read and verify the OpenTelemetry Collector YAML configuration."""
    if not yaml_path.exists():
        raise FileNotFoundError(f"Collector YAML not found: {yaml_path}")

    cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    otlp = cfg.get("receivers", {}).get("otlp", {}).get("protocols", {})
    processors = cfg.get("processors", {})
    exporters = cfg.get("exporters", {})
    pipelines = cfg.get("service", {}).get("pipelines", {})

    return {
        "yaml_path": str(yaml_path),
        "grpc_endpoint": otlp.get("grpc", {}).get("endpoint"),
        "http_endpoint": otlp.get("http", {}).get("endpoint"),
        "memory_limiter": processors.get("memory_limiter"),
        "batch_processor": processors.get("batch"),
        "exporters": exporters,
        "traces_pipeline": pipelines.get("traces"),
    }


if __name__ == "__main__":
    import json

    print(json.dumps(verify_collector_config(), indent=2))
