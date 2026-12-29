# Gemini & Groq Integration Report (FastAPI + DuckDB + React)

**Date:** 2026-12-29  
**Worklet:** `26LAI18VITC` · **Samsung PRISM** · **VIT Chennai**  
**Scope:** Wired existing Google Gemini and Groq integrations into the FastAPI + DuckDB + React workflow with strict mock/live distinction, explicit missing-credential errors, real token & cost tracking, and dynamic trace capture.

---

## 1. Actual Model Identifiers Used (From Existing `model_config.py`)
- **Mock (Offline):** `DeterministicMockChatModel` (`provider="mock"`)
- **Google Gemini:** `gemini-3.5-flash-lite` via `langchain_google_genai.ChatGoogleGenerativeAI` (`provider="gemini"`, configurable via `AGENTLENS_MODEL_NAME`)
- **Groq:** `qwen/qwen3.8-27b` via `langchain_groq.ChatGroq` (`provider="groq"`, configurable via `AGENTLENS_MODEL_NAME`)

*(Note: No model names were invented; these match `src/pipelines/react/model_config.py` and `src/evaluation/generate_samsung_eval_dataset.py`.)*

---

## 2. Files Modified
- `src/sdk/agentlens/pricing.py` — Added verified 2026 provider pricing rates (`gemini-3.5-flash-lite`: `$0.30/$2.50` per 1M, `gemini-3.8-flash`: `$0.75/$3.75`, `qwen/qwen3.8-27b`: `$0.80/$4.00`, `openai/gpt-oss-20b`: `$0.17/$0.36`, `openai/gpt-oss-120b`: `$0.33/$0.71`) and `has_known_pricing()`.
- `src/pipelines/react/model_config.py` — Added explicit non-empty credential validation for `GOOGLE_API_KEY` and `GROQ_API_KEY` (raises clear `ValueError` instead of falling back to Mock or failing deep inside client calls).
- `src/pipelines/react/instrumentation/langchain_handler.py` — Added `_extract_provider_name()` (`agentlens.model.provider`), normalized `pricing.py` import fallback (`agentlens.pricing` / `src.sdk.agentlens.pricing`), and recorded `agentlens.cost.usd` **only** when `has_known_pricing(model_name)` is `True`.
- `src/dashboard/backend/schemas.py` — Extended `CustomRunResponse` with `model_name`, `execution_mode` (`"mock" | "live_api"`), `status`, `latency_ms`, `input_tokens`, `output_tokens`, `total_tokens`, and `cost_usd`.
- `src/dashboard/backend/duckdb_store.py` — Added `_normalize_response_text()` (fixes Gemini list-of-text-blocks responses), reads back live trace metrics from DuckDB on `run_custom_prompt()`, and sets tokens/cost to `None` for Mock runs so synthetic metrics are never shown as live API data.
- `src/dashboard/frontend-react/src/components/CustomPromptPanel.jsx`, `SpanInspector.jsx`, `src/index.css` — Updated provider dropdown (`Mock (Offline)`, `Google Gemini`, `Groq`), added `MOCK (OFFLINE)` vs `LIVE API` badges, and rendered provider, actual model name, trace ID, status, latency, tokens, cost, and response.
- `tests/test_integrated_features.py`, `tests/test_fastapi_dashboard.py` — Updated mock cost assertion and added tests for missing credentials (`400`), mock mode isolation, and live Gemini + Groq execution via FastAPI.

---

## 3. Working Providers & Verified Live API Execution Results

Executed live against real APIs through `POST http://127.0.0.1:5173/api/run_custom` → Vite proxy → FastAPI `uvicorn` (`127.0.0.1:8000`) → DuckDB (`database/agentlens_traces.duckdb`):

| Provider & Pipeline | Execution Mode | Model Identifier | Status | Trace ID | Span Kinds Captured | Latency (ms) | Input / Output / Total Tokens | Est. Cost (USD) |
|---|---|---|---|---|---|---:|---|---:|
| **Mock** (`react`) | `mock` | `DeterministicMockChatModel` | `OK` | `b47ab93bd369fb0710dfdb81e869ed3d` | `['agent_step', 'llm', 'tool', 'llm']` | `194.343` | `null` (`N/A (Mock)` in UI) | `null` (`N/A (Mock)`) |
| **Google Gemini** (`rag`) | `live_api` | `gemini-3.5-flash-lite` | `OK` | `be6e1a0d5d039d917968d3be376fa985` | `['agent_step', 'retrieval', 'llm', 'tool', 'llm']` | `20313.119` | `512` / `101` / **`613`** | **`$0.000406`** |
| **Groq** (`react`) | `live_api` | `qwen/qwen3.8-27b` | `OK` | `e846851af20fd3bed9d248ab798306cf` | `['agent_step', 'llm', 'tool', 'llm']` | `1178.838` | `1051` / `122` / **`1173`** | **`$0.001329`** |

---

## 4. Automated Test Suite Results
- **Command:** `py -m pytest -v` (with React build `npm run build` passing in `1.39s`)
- **Result:** **42 passed, 0 failed, 0 skipped** in `32.38s` (2 harmless `UserWarning` notices from `langchain_google_genai` that `temperature` is ignored for `gemini-3.5-flash-lite`).
- **Verified Behaviors:**
  - `test_custom_mock_and_missing_key_errors`: Empty `GOOGLE_API_KEY` / `GROQ_API_KEY` return HTTP `400` with explicit error message and never silently fall back to Mock.
  - `test_custom_live_gemini_and_groq_via_fastapi`: Real Gemini (`rag`) and real Groq (`react`) both execute end-to-end, generate dynamic DuckDB traces with `llm`, `retrieval` (for RAG), and `tool` spans, and capture real tokens + verified pricing.
  - Synthetic evaluation dataset (`data/synthetic/samsung_eval_dataset.csv`) and benchmark DB (`database/agentlens.db`) remain untouched.

---

## 5. Token Tracking Status & Remaining Limitations
- **Token Tracking Status:** Fixed across both `InMemorySDKAdapter` and `OTelSDKAdapter` (`DuckDB` + `SQLite`), recording `agentlens.tokens.input`, `agentlens.tokens.output`, `llm.input_tokens`, `llm.output_tokens`, `agentlens.model.provider`, `agentlens.model.name`, and `agentlens.cost.usd` (only when verified pricing exists).
- **Remaining Limitations:**
  - `gemini-3.5-flash-lite` emits a `langchain_google_genai` warning when `temperature=0.0` is passed; no functional impact.
  - Model selection in the React UI uses the configured defaults (`gemini-3.5-flash-lite` and `qwen/qwen3.8-27b`, overridable via `AGENTLENS_MODEL_NAME` in `.env`) rather than a per-request model dropdown.
  - Multimodal ASR/TTS pipeline and OpenTelemetry Collector live streaming remain scheduled for subsequent milestones.
