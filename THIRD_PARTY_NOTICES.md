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

The complete original Git commit history and authorship from `sizwinz/EcoSpot` are preserved in this repository (28 upstream commits starting from `7babdb8` through `6b467b2`).

---

## Modifications by Team AUTOBOT (CarbonKhata)

Under **Build to Lead Challenge 2026–27 (BIMTECH × Reskilll)** — Track: *Sustainability & Climate*, Team AUTOBOT (Lucky Gupta, Prince Pandey, Aaditya Prajapati) adapted and rebranded the EcoSpot foundation into **CarbonKhata**:

- Rebranded active application UI, metadata, API titles/descriptions, prompts, PWA manifest, storage keys, export filenames, and deployment blueprint from EcoSpot to CarbonKhata.
- Created original CarbonKhata vector logo, transparent PNG mark, favicon, Apple touch icon, PWA icons, and light/dark brand lockups.
- Added missing `pypdf` and `python-dotenv` dependencies to `backend/requirements.txt` and configured local environment loading (`backend/.env` / `frontend/.env`).
- Restricted default FastAPI CORS origins via `CORS_ORIGINS` instead of combining `allow_origins=["*"]` with `allow_credentials=True`.
- Fixed `render.yaml` service names and `VITE_API_URL` normalization for hostname values.
- Added Windows setup and startup automation (`setup.bat`, `setup.ps1`, `start.bat`, `start.ps1`), `.gitattributes`, updated `.gitignore`, and project documentation.
- Preserved original MIT `LICENSE` and archived the original README at `docs/UPSTREAM_README.md`.

Team AUTOBOT does **not** claim authorship of the original EcoSpot codebase or upstream commits.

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
- **Pydantic** — MIT License
- **python-multipart** — Apache-2.0 License
- **pypdf** — BSD-3-Clause License
- **python-dotenv** — BSD-3-Clause License
- **pytest** — MIT License

### Frontend (JavaScript / TypeScript)
- **React & React DOM** — MIT License
- **Vite** — MIT License
- **TypeScript** — Apache-2.0 License
- **Tailwind CSS** — MIT License
- **Radix UI Primitives** — MIT License
- **Recharts** — MIT License
- **Lucide React** — ISC License
- **jsPDF** — MIT License
- **jsPDF-AutoTable** — MIT License
- **react-markdown** — MIT License
- **vite-plugin-pwa** — MIT License
- **clsx / class-variance-authority / tailwind-merge** — MIT / Apache-2.0 Licenses
