# Environment Variables Reference

CarbonKhata keeps backend and frontend environment configuration strictly separated. Never commit `.env` files containing real credentials, `backend/.data/.session_secret`, SQLite databases, backups, or private uploaded files to Git.

---

## Frontend (`frontend/.env`)

Template: [`frontend/.env.example`](../frontend/.env.example).

> **Security Rule**: Vite statically embeds every `VITE_*` variable into client-side JavaScript. **Never** place API keys, database URLs, session secrets, passwords, or private tokens inside `frontend/.env`.

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `VITE_API_URL` | Required for static builds on separate origins | `http://127.0.0.1:8000/api` in local dev; falls back to same-origin `/api` in builds | Backend API base URL (including `/api`). For separate HTTPS frontend and API domains, place both under the same registrable site so `SameSite=Lax` cookies work cleanly. |

---

## Backend (`backend/.env`)

Template: [`backend/.env.example`](../backend/.env.example). Loaded via `python-dotenv` and parsed by the typed `Settings` dataclass in `backend/app/config.py`. Secret fields are marked `repr=False` and must never be printed or logged.

### Core Server & Origins

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `APP_ENV` | No | `development` | One of `development`, `test`, `staging`, `production`. Production enables fail-closed checks on `DATABASE_MODE`, `SESSION_SECRET`, `COOKIE_SECURE`, `PRIVATE_STORAGE_DIR`, `APP_BASE_URL`, and `CORS_ORIGINS`. |
| `HOST` | No | `127.0.0.1` | Host interface bound by Uvicorn when running `backend/run.py`. |
| `PORT` | No | `8000` | Port bound by Uvicorn when running `backend/run.py`. |
| `CORS_ORIGINS` | **Yes in production** | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173` | Comma-separated allowed browser origins. In production, every entry must be a public HTTPS origin and the list must include `APP_BASE_URL`. |
| `APP_BASE_URL` | **Yes in production** | `http://127.0.0.1:5173` | Public frontend origin used in Carbon Passport verification links and QR codes. In production, must be a public HTTPS origin without path, query, or fragment. |

### Database & Private Storage

CarbonKhata uses **explicit** database mode selection with **zero silent fallback** from PostgreSQL to SQLite.

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `DATABASE_MODE` | **Yes in production** | `sqlite_dev` | Either `sqlite_dev` or `postgres`. Must be `postgres` when `APP_ENV=production`. |
| `DATABASE_URL` | Conditional | *(empty in dev)* | When `APP_ENV=development` and `DATABASE_MODE=sqlite_dev` with `DATABASE_URL` empty, resolves to `sqlite:///<backend>/.data/carbonkhata.db`. For PostgreSQL, `postgres://` and `postgresql://` URLs are normalized to `postgresql+psycopg://`. Startup fails explicitly if misconfigured. |
| `PRIVATE_STORAGE_DIR` | **Yes in production** | `backend/.data/private_uploads` | Absolute path on persistent storage in production (outside static/public web directories). In Render, `/var/data/private_uploads`. |

### Session & Cookie Security

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `SESSION_SECRET` | **Yes in production** | *(generated locally in dev)* | In non-production, if empty, a CSPRNG secret is generated and persisted at `backend/.data/.session_secret` (outside VCS). In production, startup fails if empty. |
| `COOKIE_SECURE` | No (`true` in production) | `false` | Sets `Secure` on `ck_session` and `ck_csrf` cookies. Must be `true` when `APP_ENV=production`. Keep `false` for local HTTP `127.0.0.1`. |
| `SESSION_TTL_HOURS` | No | `24` | Session lifetime in hours (`ck_session` is HttpOnly, `SameSite=Lax`; only SHA-256 token hashes are stored in the database). |

### Optional Cloud AI Provider (Google Gemini)

CarbonKhata runs all core accounting, duplicate checking, planning, financing, Carbon CFO, and QR passport workflows with **no API key configured**.

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `GEMINI_API_KEY` | No | *(empty)* | Optional Google AI Studio key for consented `gemini_only` document extraction and chat enhancement. Sent exclusively via the `x-goog-api-key` header. Legacy `GOOGLE_API_KEY`, Ollama, and earlier multi-provider variables are not read. |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Exact Gemini model identifier sent to the Gemini REST API. |

### Optional Read-Only Accounting Connector

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `TALLY_CONNECTOR_URL` | No | *(empty)* | Optional loopback-only read-only TallyPrime XML endpoint configuration. Validated as loopback and never auto-probed or connected automatically. |

---

## Fail-Closed & Graceful Degradation Rules

1. **Production hardening**: `APP_ENV=production` refuses to start without `DATABASE_MODE=postgres`, an explicit PostgreSQL `DATABASE_URL`, an absolute `PRIVATE_STORAGE_DIR`, `SESSION_SECRET`, `COOKIE_SECURE=true`, and public HTTPS `APP_BASE_URL` included in `CORS_ORIGINS`.
2. **No silent database fallback**: SQLite is used only when `DATABASE_MODE=sqlite_dev` is set explicitly outside production.
3. **Zero-call AI status**: `GET /api/chat/status` makes zero network calls. Live checks run strictly on manual invocation (`backend/scripts/diagnose_ai.py` or `POST /api/chat/diagnose`).
4. **No-key operation**: Digital PDFs, CSVs, and TXT files parse locally; scanned PDFs/images return `manual_required`; chat uses the deterministic local Carbon CFO engine scoped to authorized workspace or buyer-allowlisted data.

---

## Render Deployment Notes (`render.yaml`)

- Configure the API service (`carbonkhata-api`) and static frontend (`carbonkhata-web`) on HTTPS custom subdomains under the same registrable domain so `SameSite=Lax` session cookies are sent on API requests. Separate default `onrender.com` hosts are cross-site.
- Set `DATABASE_URL` and `SESSION_SECRET` on the API service (`render.yaml` supports `generateValue: true` for `SESSION_SECRET`). Leave `GEMINI_API_KEY` unset unless you intend to enable optional cloud AI.
- The API service mounts a persistent disk at `/var/data` (`PRIVATE_STORAGE_DIR=/var/data/private_uploads`) and runs `alembic upgrade head` via `preDeployCommand`.
- Keep auto-deploy disabled until you have backed up any existing PostgreSQL database and verified the migration on a disposable copy.
- Reference: [Render Blueprint Spec](https://render.com/docs/blueprint-spec) · [Custom Domains](https://render.com/docs/custom-domains) · [Persistent Disks](https://render.com/docs/disks)
