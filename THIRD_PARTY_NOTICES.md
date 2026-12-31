# Third-Party Notices & Open-Source Attribution

CarbonKhata builds upon the open-source foundation of **EcoSpot**, licensed under the MIT License.

---

## Upstream Foundation: EcoSpot

- **Project Name**: EcoSpot (Industrial Decarbonization, Emission Leak-Point Detection & Circularity Platform)
- **Original Repository**: https://github.com/sizwinz/EcoSpot
- **Upstream Commit SHA**: `6b467b26d28e60f88a42dd53ec7153c52ee3def4`
- **Original Branch**: `main` (tracked locally as `upstream/main`)
- **Original Context**: Developed for HackOut'26 at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT), Gandhinagar, Gujarat.
- **Original Copyright**: Copyright (c) 2026 EcoSpot Team (HackOut'26 DA-IICT)
- **License**: MIT License (full license text preserved in [LICENSE](LICENSE))

The complete original Git commit history and authorship from `sizwinz/EcoSpot` are preserved in this repository (28 upstream commits starting from `7babdb8` through `6b467b2`). An archived copy of the upstream README is retained at [docs/UPSTREAM_README.md](docs/UPSTREAM_README.md).

---

## CarbonKhata Modifications

CarbonKhata adapts and significantly extends the EcoSpot foundation into an independently maintained carbon accounting and financial decision-support platform for MSME suppliers, currently maintained by **Lucky Gupta** ([GitHub](https://github.com/lucky5111397)).

Historical contributors to the CarbonKhata fork include Lucky Gupta, Prince Pandey, and Aaditya Prajapati. CarbonKhata does not claim authorship of the original upstream EcoSpot codebase or commits.

Summary of major changes relative to upstream commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`:

- Rebranded active application UI, metadata, API titles and descriptions, prompts, PWA manifest, storage keys, export filenames, brand assets, and deployment configuration to CarbonKhata.
- Created CarbonKhata vector and raster logo assets, favicons, Apple touch icons, and PWA icons.
- Added persistent SQLAlchemy 2 + Alembic database architecture (`0001_initial_schema` through `0004_gemini_only_consent`, 32 application tables + `alembic_version`), supporting explicit SQLite development and PostgreSQL production modes with no silent fallback.
- Implemented Argon2id password hashing, HttpOnly session and double-submit CSRF cookies, multi-organisation/facility RBAC (`owner`, `operator`, `buyer_reviewer`), optimistic locking, expiring hashed invitations, and secret-free audit logging.
- Replaced hardcoded bill parsing defaults with honest, non-fabricating extraction (`invoice_number` / `account_number` separation, private UUID storage, bounded PDF rendering via `pypdfium2`, optional redacted Google Gemini REST integration), `defusedxml` TallyPrime XML / accounting CSV import, and local deterministic voice/transcript drafting.
- Built pure-Python `Decimal` calculation, versioned emission factor provenance, evidence quality self-assessment and anomaly review, two-period efficiency comparisons, exact branch-and-bound portfolio optimization with an independent verifier, operational checklists, MSME financing scheme registry and simulator, buyer reduction targets, implementation impact tracking, deterministic offline Carbon CFO assistant, and verifiable Carbon Passports with pure-Python ISO/IEC 18004 QR SVGs.
- Added a 20-field server-side buyer report allowlist, immutable report revisions, multi-facility rollup, and clarification threads.
- Upgraded the frontend with shadcn/ui primitives, light/dark semantic tokens, English and Hindi (`en`/`hi`) localization, formula-safe CSV exports, lazy-loaded jsPDF reports, and Workbox caching rules that exclude `/api/*` and private routes.
- Hardened backend CORS, production fail-closed configuration, and environment templates; added local setup/startup scripts, open-source documentation, and CI checks.

---

## Upstream MIT License Text

```text
MIT License

Copyright (c) 2026 EcoSpot Team (HackOut'26 DA-IICT)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## Major Open-Source Dependencies

### Backend (Python)
- **FastAPI** — MIT License
- **Uvicorn** — BSD-3-Clause License
- **Pydantic** & **email-validator** — MIT / Unlicense
- **SQLAlchemy** — MIT License
- **Alembic** — MIT License
- **psycopg** — LGPL-3.0-or-later License
- **argon2-cffi** — MIT License
- **httpx** — BSD-3-Clause License
- **Pillow** — HPND / MIT-CMU License
- **pypdf** — BSD-3-Clause License
- **pypdfium2** — Apache-2.0 / BSD-3-Clause License
- **defusedxml** — PSF-2.0 License
- **python-dotenv** — BSD-3-Clause License
- **python-multipart** — Apache-2.0 License
- **pytest** — MIT License

### Frontend (JavaScript / TypeScript)
- **React & React DOM** — MIT License
- **Vite** — MIT License
- **TypeScript** — Apache-2.0 License
- **Tailwind CSS** — MIT License
- **Radix UI Primitives** — MIT License
- **class-variance-authority** / **clsx** / **tailwind-merge** — Apache-2.0 / MIT Licenses
- **Recharts** — MIT License
- **Lucide React** — ISC License
- **Sonner** — MIT License
- **jsPDF** & **jsPDF-AutoTable** — MIT License
- **react-markdown** — MIT License
- **vite-plugin-pwa** — MIT License
- **oxlint** — MIT License
