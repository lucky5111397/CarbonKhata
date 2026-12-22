# Environment Variables Reference

CarbonKhata separates backend and frontend environment configuration. Never commit `.env` files containing real credentials to Git. Both `backend/.env` and `frontend/.env` are excluded via `.gitignore`.

---

## Frontend (`frontend/.env`)

Copy `frontend/.env.example` → `frontend/.env` if you need to override the local default.

> **Security Rule**: Vite bundles every `VITE_*` variable into client-side JavaScript. Never place API keys, database URLs, or private secrets inside `frontend/.env`.

| Variable | Required | Default in Code | Description | Where Used |
| :--- | :---: | :--- | :--- | :--- |
| `VITE_API_URL` | No | `http://127.0.0.1:8000/api` | Base URL (or bare Render hostname) of the CarbonKhata FastAPI backend. The helper `resolveApiBaseUrl()` automatically normalizes missing `https://` schemes (for remote hosts) and missing `/api` suffixes. | `frontend/src/services/api.ts` |

---

## Backend (`backend/.env`)

Copy `backend/.env.example` → `backend/.env`. Both `backend/run.py` and `backend/app/main.py` call `python-dotenv`'s `load_dotenv()` on startup so values in `backend/.env` are loaded automatically.

| Variable | Required | Default in Code | Description | Where Used |
| :--- | :---: | :--- | :--- | :--- |
| `HOST` | No | `127.0.0.1` | Host interface bound by Uvicorn when running `python run.py`. | `backend/run.py` |
| `PORT` | No | `8000` | Port bound by Uvicorn when running `python run.py`. | `backend/run.py` |
| `CORS_ORIGINS` | No | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173` | Comma-separated list of allowed browser origins for CORS. If set to `*`, `allow_credentials` is automatically disabled for CORS spec compliance. | `backend/app/main.py` |
| `OLLAMA_BASE_URL` | No | `http://localhost:11434` | Local Ollama server base URL (primary AI provider when reachable). | `backend/app/routers/chat.py`, `backend/app/services/chat_engine.py`, `backend/app/services/bill_extractor.py` |
| `OLLAMA_MODEL` | No | `qwen3:8b` | Ollama model tag used for advisory chat and utility bill structuring. | `backend/app/routers/chat.py`, `backend/app/services/chat_engine.py`, `backend/app/services/bill_extractor.py` |
| `GEMINI_API_KEY` | No | *(empty)* | Google Gemini API key (secondary AI fallback calling `gemini-2.5-flash` via REST). Obtain manually from Google AI Studio if desired. | `backend/app/routers/chat.py`, `backend/app/services/chat_engine.py`, `backend/app/services/bill_extractor.py` |
| `GOOGLE_API_KEY` | No | *(empty)* | Alternate alias checked if `GEMINI_API_KEY` is unset (`os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")`). | `backend/app/routers/chat.py`, `backend/app/services/chat_engine.py`, `backend/app/services/bill_extractor.py` |

---

## Graceful Degradation Without API Keys

Basic application startup and core workflows **do not require any paid API keys**:

1. **Emissions & Hotspots**: Computed deterministically by `emission_engine.py`.
2. **Recommendations & Simulator**: Computed deterministically by `circular_recommender.py` and `scenario_simulator.py`.
3. **AI Chat Assistant**: Checks local Ollama → Gemini API key → deterministic `Industrial Expert Policy Engine` (`_generate_expert_response`).
4. **Utility Bill / Challan Parser**: Extracts text via `pypdf`/UTF-8/latin-1, then checks local Ollama → Gemini API key → deterministic Gujarat DISCOM regex parser (`_parse_heuristic_gujarat_bill`).

---

## Manual Credentials Needed Later (Phase 2 / Optional)

- **`GEMINI_API_KEY`** (from Google AI Studio) — only if you want cloud Gemini `2.5-flash` fallback when Ollama is not running.
- **No other credentials** are used by the current Phase 1 codebase.
