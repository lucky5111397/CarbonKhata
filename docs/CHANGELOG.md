# Changelog

All notable changes to **CarbonKhata** are documented in this file. The project originates from the open-source [EcoSpot](https://github.com/sizwinz/EcoSpot) repository (commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`).

---

## [1.0.0-phase1] — 2026-12-22

### Phase 1: Foundation Cloning, Rebranding, Brand Identity & Local Environment Setup

#### Added
- Original **CarbonKhata** visual identity combining carbon measurement (hexagonal ring), financial accounting ledger ("Khata"), and sustainability (leaf motif) using palette `#005F4B`, `#00876C`, `#102A43`, `#FFFFFF`, `#F7FAF9`, and `#172B2D`:
  - `frontend/public/carbonkhata-logo.svg`, `frontend/public/carbonkhata-mark.svg`, `frontend/public/carbonkhata-logo.png`
  - `frontend/public/favicon.svg`, `frontend/public/favicon.png`, `frontend/public/favicon.ico`
  - `frontend/public/apple-touch-icon.png`, `frontend/public/pwa-icon.svg`, `frontend/public/pwa-192x192.png`, `frontend/public/pwa-512x512.png`
  - `docs/brand/carbonkhata-logo-light.{svg,png}`, `docs/brand/carbonkhata-logo-dark.{svg,png}`, `docs/brand/carbonkhata-logo-512.png`, `docs/brand/carbonkhata-mark-transparent.png`
- Windows automation scripts (space-safe paths, idempotent checks, port conflict detection):
  - `setup.bat`, `setup.ps1`, `start.bat`, `start.ps1`
- Repository hygiene files: `.gitattributes`, expanded `.gitignore`.
- Comprehensive documentation:
  - `README.md`, `THIRD_PARTY_NOTICES.md`, `docs/CODEBASE_AUDIT.md`, `docs/ARCHITECTURE.md`, `docs/LOCAL_SETUP.md`, `docs/ENVIRONMENT_VARIABLES.md`, `docs/KNOWN_ISSUES.md`, `docs/CHANGELOG.md`, `docs/UPSTREAM_README.md`.
- Missing Python dependencies in `backend/requirements.txt`: `pypdf>=5.0.0` and `python-dotenv>=1.0.0`.
- `backend/.env` automatic loading via `python-dotenv` in `backend/run.py` and `backend/app/main.py`.
- Configurable `CORS_ORIGINS` environment variable in `backend/app/main.py`.
- Safe `VITE_API_URL` normalization (`resolveApiBaseUrl()`) in `frontend/src/services/api.ts`.

#### Changed
- Rebranded active frontend, backend, PWA manifest, browser storage keys (`carbonkhata_wizard_quick_inputs`), Workbox cache name (`carbonkhata-google-fonts-cache`), PDF/CSV/JSON export filenames, AI system prompts, API metadata (`carbonkhata-api`), frontend package (`carbonkhata-frontend`), and `render.yaml` (`carbonkhata-api`, `carbonkhata-web`, `PYTHON_VERSION=3.12.10`, `autoDeploy: false`) to **CarbonKhata**.
- Removed active competition branding (`HackOut'26 DA-IICT`) from the UI footer while preserving legitimate upstream attribution in `LICENSE`, `THIRD_PARTY_NOTICES.md`, and `docs/UPSTREAM_README.md`.
- Applied non-breaking `npm audit fix` (no `--force`) to remediate critical and high vulnerabilities in frontend dependencies (reduced from 14 vulnerabilities to 4 moderate transitive advisories in `vite-plugin-pwa`).
- Configured Git `upstream` push guard (`no_push`) and local `origin` pointing to `https://github.com/lucky5111397/CarbonKhata.git` (no remote push performed).

#### Removed
- Removed obsolete upstream logo files `frontend/public/EcoSpot.png` and `frontend/public/CarbonLens.png` from the active public directory (preserved in upstream Git history).

---

## Upstream Baseline: EcoSpot (`6b467b26d28e60f88a42dd53ec7153c52ee3def4`)

The complete upstream history of 28 commits (`7babdb8` through `6b467b2`) is preserved in Git. See `git log` and `docs/UPSTREAM_README.md` for historical details.
