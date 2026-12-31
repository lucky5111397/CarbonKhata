# Known Issues & Limitations

This document tracks active limitations, deferred dependency advisories, and verification caveats for CarbonKhata.

---

## Active Limitations

| Area | Status | Details & Workaround |
| :--- | :--- | :--- |
| **Frontend moderate npm advisories** | Deferred (breaking downgrade) | `vite-plugin-pwa@1.3.0` transitively depends on `workbox-build`, which pulls vulnerable `glob` / `minimatch` ranges (`npm audit` reports moderate advisories). Resolving them via `npm audit fix --force` downgrades `vite-plugin-pwa` to `1.1.0`; re-evaluate when an upstream non-breaking release ships. |
| **Devanagari PDF export** | Limitation | Direct `jsPDF` downloads use built-in Helvetica fonts without Devanagari glyph coverage. Use the browser's **Print to PDF** workflow (`@media print` light stylesheet) for full Hindi rendering. |
| **Localhost Carbon Passport QR codes** | Expected | When `APP_BASE_URL` is `http://127.0.0.1:5173`, generated QR codes resolve only on the machine running CarbonKhata. Configure a reachable HTTPS `APP_BASE_URL` in deployed environments for cross-device scanning. |
| **Revocation of previously downloaded exports** | Inherent limit | Revoking an access grant or Carbon Passport blocks all future server retrieval immediately, but cannot delete PDF, CSV, or JSON copies already saved by a recipient prior to revocation. |
| **Emission factor provenance (`CALC-06`)** | Owner adoption required | Natural gas, LPG, and biomass factor basis discrepancies are resolved in `VERIFIED_PUBLISHED_REFERENCE_FACTORS` (25 adoptable entries + 15 guidance items). Several materials (e.g., aluminium, cotton, polyester, milk, cement, pig iron) provide literature ranges only and require supplier EPD/SDS values rather than a single default factor. Non-demo workspaces must explicitly adopt and approve factors. See [EMISSION_FACTOR_SOURCES.md](EMISSION_FACTOR_SOURCES.md). |
| **MSME financing scheme terms** | Periodic check required | The offline scheme registry (`2026.12.30-v1`) flags schemes requiring official circular verification (`verification_required`) and enforces dynamic expiry dates (e.g., `MSE_GIFT` / `MSE_SPICE` after `2027-03-31`). Always verify current terms with the issuing authority or lender before making commitments. See [FINANCING_SOURCES.md](FINANCING_SOURCES.md). |
| **Same-site cookie requirement on separate hosts** | Deployment constraint | `ck_session` uses `SameSite=Lax`. If frontend and API run on separate HTTPS hosts in production, place both under custom subdomains of the same registrable domain rather than distinct `onrender.com` default subdomains. See [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md). |
| **Not independent certification or assurance** | Product boundary | CarbonKhata provides internal decision-support estimates and supplier-reported disclosures. Outputs are not regulatory filings, government certification, or third-party assurance. |
| **Scanned PDFs / images without Gemini** | Expected degradation | Without `GEMINI_API_KEY` and explicit `gemini_only` consent, binary images and scanned PDFs return `manual_required` rather than attempting lossy text decoding or inventing values. |
| **Browser voice recognition availability** | Browser-dependent | The Web Speech API requires a supporting browser and explicit microphone permission + privacy consent. Manual transcript entry works in all browsers without microphone access. |
| **Legacy `AuditWizard.tsx` size** | Tech debt (low priority) | Legacy quick-setup presets and the stage editor remain inside `AuditWizard.tsx`; modular ledger, document review, and Tally import views live in separate components. |

---

## Resolved Major Issues (Summary)

Key defects inherited from the original baseline that have been fixed:

- **Fabricated bill extraction defaults**: Removed all hardcoded electricity, fuel, issuer, bill number, date, and amount fallbacks. Missing fields stay `None` with explicit review statuses; explicit `0` is preserved.
- **Consumer-No / Bill-No collision & multiline billing periods**: Separated `invoice_number` and `account_number` extraction and constrained `billing_period` to single-line matching.
- **Artificial savings floors & JS fallbacks**: Removed the `₹60,000` minimum annual savings floor and browser-side calculation fallbacks (`0.81` grid factor, `|| 8` tariff defaults, divergent Pareto cutoffs). All authoritative math runs in Python `Decimal`.
- **Water & recycling alias mismatches**: Mapped `softened_water` / `treated_water` to `process_water` (`0.0003` legacy preset, plus DESNZ 2025 references) instead of `general: 1.50`, and normalized `recycled` to `recycled_offsite`.
- **CORS & upload hardening**: Replaced `allow_origins=["*"]` with credentialed explicit `CORS_ORIGINS`, enforced 15 MiB caps, magic-byte validation, encrypted PDF rejection, bounded image rendering, UUID private storage, and `defusedxml` XML parsing.
- **Report invalidation & privacy**: Source edits invalidate `ready_for_approval`, `approved`, and `shared` reports; all buyer endpoints, exports, Carbon Passports, and buyer-mode chat enforce the 20-field allowlist.
- **Legacy AI removal**: Removed Ollama, `GOOGLE_API_KEY`, and earlier multi-provider settings in favor of optional Google Gemini (`gemini-3.5-flash-lite`) via migration `0004_gemini_only_consent`, with full offline deterministic fallback.
