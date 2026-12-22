# Storage and Evaluation Design

## Data flow
1. AgentLens emits OpenTelemetry spans.
2. OTLP transports spans to the Collector (gRPC 4317 / HTTP 4318).
3. Collector batches and writes JSON telemetry to a local file exporter.
4. A batch ingestion job normalizes flat AgentLens JSON or OTLP JSON into a stable `spans` table.
5. DuckDB queries the table; the same table is exported as Parquet for portable columnar storage.
6. Evaluation functions consume run-level distributions and scorer outcomes.

## Why this MVP design
- OpenTelemetry/OTLP keeps collection vendor-neutral and separates app instrumentation from storage.
- Collector centralizes receiving, batching and export configuration.
- DuckDB provides local SQL analytics without operating a server.
- Parquet is compressed, columnar and portable for downstream analytics.
- Batch ingestion keeps the first version simple; production streaming/continuous ingestion can be added later.

## Table grain
One row per span. Primary analytical identifiers: `run_id`, `trace_id`, `span_id`. `kind` classifies LLM/tool/retrieval/etc. Standard columns hold common query fields; `attributes_json` preserves additional attributes.

## Metrics
- Span latency: continuous percentile by run and span kind.
- Run cost: sum of recorded span cost, after agreeing which span owns cost to avoid duplicate aggregation.
- Tool chain: chronological span names grouped by trace.
- Run comparison: span count, latency percentiles, cost, tokens and error rate.

## Drift
- KS two-sample test: compares latency distributions between two runs.
- Two-proportion z-test: compares success proportions.
- Default alpha 0.05. Report p-values, sample sizes and effect/rate values; statistical significance does not explain the root cause.

## Known limitations
- The current sample is small and synthetic/demo-like (48 spans); do not use it to claim production throughput.
- Existing spans are not guaranteed to have parent-span IDs; operation chains are ordered by timestamp, not guaranteed to reconstruct a strict parent-child tree.
- Current data has no explicit ground-truth task-success label. Task success scoring must be attached to benchmark outputs.
- Query speed must be measured on declared hardware and larger datasets before reporting a performance claim.
