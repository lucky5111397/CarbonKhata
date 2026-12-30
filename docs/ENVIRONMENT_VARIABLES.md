# Environment Variables Reference

CarbonKhata keeps backend and frontend environment configuration strictly separated. Never commit `.env` files containing real credentials, `backend/.data/.session_secret`, SQLite databases, or private uploaded files to Git.

---

- **`AMD_TOKENLAB_API_KEY` / `GEMINI_API_KEY` handling**: Existing `backend/.env` keys are preserved untouched (values are never read into documentation or printed). The template `backend/.env.example` keeps `AMD_TOKENLAB_API_KEY=` and `GEMINI_API_KEY=` empty.

---

## Frontend (`frontend/.env`)

Template: `frontend/.env.example`.

> **Security Rule**: Vite statically embeds every `VITE_*` variable into client-side JavaScript. **NEVER** place API keys, database URLs, session secrets, passwords, or private tokens inside `frontend/.env`.

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `VITE_API_URL` | **Yes for the Render static site** | Local Vite dev uses `http://127.0.0.1:8000/api`. Builds fall back to same-origin `/api`. | Set the API origin before building. For separate HTTPS frontend and API domains, use two hosts under one registrable domain. For a local preview, point this at the isolated local API before building. |

---

## Backend (`backend/.env`)

Template: `backend/.env.example`. Loaded via `python-dotenv` and parsed by the typed `Settings` dataclass in `backend/app/config.py` (`get_settings()`). Secret values are marked `repr=False` and must never be printed or logged.

### Core Server & Environment

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `APP_ENV` | No | `development` | Runtime environment (`development` or `production`). Controls session secret fail-closed enforcement, cookie security enforcement, and SQLite dev allowance. |
| `HOST` | No | `127.0.0.1` | Host interface bound by Uvicorn when running `backend/run.py`. |
| `PORT` | No | `8000` | Port bound by Uvicorn when running `backend/run.py`. |
| `CORS_ORIGINS` | **Yes in production** | Local Vite dev and preview origins on ports `5173` and `4173`. | Comma-separated browser origins. In production, every entry must be an HTTPS origin and the list must include `APP_BASE_URL`. |
| `APP_BASE_URL` | **Yes in production** | `http://127.0.0.1:5173` | Public frontend origin used in Passport verification links and QR codes. In production, use an HTTPS origin without a path, query or fragment. |

### Database & Private Storage

CarbonKhata uses **explicit** database mode selection with **zero silent fallback** from PostgreSQL to SQLite.

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `DATABASE_MODE` | **Yes in production** | `sqlite_dev` | Set `postgres` in production. |
| `DATABASE_URL` | Conditional | *(empty in dev)* | In `development` + `sqlite_dev` with `DATABASE_URL` empty, resolves to `sqlite:///<backend>/.data/carbonkhata.db` (outside public web directories). When `DATABASE_MODE=postgres` or `APP_ENV=production`, `DATABASE_URL` must be configured explicitly (`postgres://` and `postgresql://` URLs are normalized to `postgresql+psycopg://`). If a configured DB fails to connect, startup/queries fail loudly instead of falling back to SQLite. |
| `PRIVATE_STORAGE_DIR` | **Yes in production** | `backend/.data/private_uploads` in development. | Absolute path on the backend's persistent disk. The Render API mounts its disk at `/var/data` and stores uploaded documents at `/var/data/private_uploads`. |

### Session & Cookie Security

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `SESSION_SECRET` | **Yes in prod** | *(generated locally in dev)* | Signing/secret key material. In `development`, if empty, `get_session_secret()` generates and persists a CSPRNG secret at `backend/.data/.session_secret` (outside VCS). In `production`, missing `SESSION_SECRET` **fails closed** with `ConfigurationError`. |
| `COOKIE_SECURE` | No (`true` in prod) | `false` | Sets the `Secure` attribute on `ck_session` and `ck_csrf` cookies. Must be `true` in `production` (fails closed otherwise). Keep `false` for plain HTTP `127.0.0.1` local development. |
| `SESSION_TTL_HOURS` | No | `24` | Session lifetime in hours before expiry (`ck_session` is HttpOnly, `SameSite=Lax`; only SHA-256 token hashes are persisted in the DB). |

### Optional AI Providers

CarbonKhata **starts and runs all core accounting, duplicate-checking, planning, and reporting workflows with zero API keys** (manual/local mode).

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `AMD_TOKENLAB_API_KEY` | No | *(empty)* | API key for primary AI provider (AMD Token Lab). Sent via `Authorization: Bearer` **only** to `AMD_TOKENLAB_BASE_URL` (`follow_redirects=False`, `trust_env=False`). Leave empty to run without AMD Token Lab. |
| `AMD_TOKENLAB_BASE_URL` | No | `https://api.tokenlab.amd.com/v1` | OpenAI-compatible base URL (trailing slashes normalized to avoid duplicate `/v1/v1/chat/completions`). |
| `AMD_TOKENLAB_MODEL` | No | `Qwen3.8-27B` | Exact model identifier sent to AMD Token Lab. |
| `GEMINI_API_KEY` | No | *(empty)* | Optional secondary cloud fallback key obtained manually from Google AI Studio. Sent exclusively via the `x-goog-api-key` header to the Gemini REST API. **The legacy `GOOGLE_API_KEY` alias is no longer read or supported.** |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Exact Gemini model ID used when `allow_fallback=True` and AMD Token Lab is unavailable/unconfigured. |

### Optional Read-Only Accounting Connector

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `TALLY_CONNECTOR_URL` | No | *(empty)* | Optional local **loopback-only** read-only TallyPrime XML endpoint configuration (`TallyConnectorConfig`). Validated as loopback and **never auto-probed** or automatically connected. |

---

## Removed Legacy Variables

The following variables from the upstream EcoSpot baseline have been **removed** from `backend/.env.example`, `backend/.env`, `backend/app/config.py`, and all launcher/deployment scripts:

- `OLLAMA_BASE_URL`
- `OLLAMA_MODEL`
- `GOOGLE_API_KEY` (use `GEMINI_API_KEY` only)

---

## Fail-Closed & Graceful Degradation Behavior

1. Production requires `SESSION_SECRET`, secure cookies, PostgreSQL, an absolute private storage path and a public HTTPS frontend origin in the explicit CORS list.
2. **Database integrity**: SQLite is only used when explicitly running `DATABASE_MODE=sqlite_dev` in non-production. PostgreSQL connection errors never fall back to SQLite.
3. **AI status vs live probes**: `GET /api/chat/status` makes **zero** external model calls. It distinguishes `configured`, `connected_last_request`, `temporarily_unavailable`, and `manual_mode` from cached metadata only. Live connectivity checks happen strictly on manual invocation (`backend/scripts/diagnose_ai.py` or `POST /api/chat/diagnose`).
4. **Without API keys**: Digital PDFs, CSVs, and TXT files parse locally via `pypdf` and deterministic rules; scanned PDFs/images remain flagged `manual_required` instead of decoding binary bytes; chat uses the deterministic rule engine strictly scoped to authorized workspace or buyer-allowlisted data.

## Render services

- Configure the frontend and API on HTTPS custom subdomains of the same registrable domain. Their origins differ, so copy the frontend origin to the API's `APP_BASE_URL` and `CORS_ORIGINS`. Set the API origin as the frontend's `VITE_API_URL`. Separate default `onrender.com` service hosts are cross-site, so `SameSite=Lax` prevents session cookies from being sent between them. [Render custom domains](https://render.com/docs/custom-domains) · [Public Suffix List](https://publicsuffix.org/list/public_suffix_list.dat)
- Configure `DATABASE_URL` and `SESSION_SECRET` in the API service. Leave the optional `AMD_TOKENLAB_API_KEY` and `GEMINI_API_KEY` blank unless the corresponding integration is approved. The paid API service provides persistent private storage and runs `alembic upgrade head` as its pre-deploy command. The static service publishes `frontend/dist` with an SPA rewrite. [Blueprint reference](https://render.com/docs/blueprint-spec) · [Persistent disks](https://render.com/docs/disks)
- Keep service auto-deploy and Blueprint Auto Sync off. Before triggering deployment, back up an existing PostgreSQL database and check the upgrade on a disposable copy. The pre-deploy migration must succeed before API startup. Confirm `/health`, sign-in, an authorised worksheet write, a persisted upload and the Passport URL on the public deployment. [Blueprint auto-sync settings](https://render.com/docs/infrastructure-as-code)
