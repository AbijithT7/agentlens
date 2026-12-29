# AgentLens frontend simplification

## Mentor walkthrough (about four minutes)

1. **Overview (30 seconds)** — Show the four FastAPI totals. Filter by source to distinguish preloaded demos, runtime mock and provider runs. The API groups repeated executions under one run ID, so a new execution can add a trace without adding a run. Any error span marks that run as failed.
2. **Run Agent (one minute)** — Choose ReAct or RAG + Tool, select Mock (Offline) and enter “Check booking BK101”. Point out the response, execution mode, timing and trace ID. The separate offline demo menu retains the predefined scenarios.
3. **Traces (90 seconds)** — Click Inspect trace. Compare the duration bars, open an operation to see the recorded name and IDs, and expand Details for raw attributes. RAG + Tool includes a retrieval step.
4. **Evaluation (one minute)** — Show the five-model Synthetic Evaluation Benchmark – 500 Records, including simulated latency and the existing ROC and precision-recall plots. Switch to A/B comparison for two recorded runs.

## Verification

- Production build passed. Edge exercised all four views at 320, 768, 1024 and 1280 px with no detected horizontal overflow in the checked layouts.
- Both mock pipelines produced new DuckDB traces. The selected IDs matched the POST responses. Span inspection, expanded attributes, source filtering, the failure scenario, five benchmark rows, both images and A/B results were checked.
- Seven offline FastAPI dashboard tests passed. QA used temporary trace databases and the read-only benchmark. No backend, original records, scores or seeds were changed.

## Limitations

- Gemini and Groq were tested with credentials disabled. Both displayed the expected error without a Mock retry. Successful external calls and live usage totals remain unverified.
- Source labels rely on the backend's run ID conventions. Unrecognized IDs remain unclassified. The trace API exposes offsets, so start and end are relative to trace start. Missing usage is shown as unavailable. The plots are existing static project assets.
