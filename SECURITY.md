# Security Policy

CarbonKhata handles sensitive operational records, uploaded invoices, authentication sessions, and buyer-shared sustainability disclosures. Security reports are taken seriously.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for suspected security vulnerabilities, credential leaks, authorization bypasses, or buyer data-boundary leaks.

Report vulnerabilities privately using GitHub's private vulnerability reporting on this repository:

- **GitHub Security Advisories**: https://github.com/lucky5111397/CarbonKhata/security/advisories/new

If private vulnerability reporting is not yet enabled on the repository, open a brief public issue asking the maintainer (**Lucky Gupta**, https://github.com/lucky5111397) for a private reporting channel **without** posting exploit details, credentials, or sensitive data.

Please include in your report (without real secrets or customer data):

- A clear summary of the vulnerability and affected component/endpoint
- Steps to reproduce using synthetic data
- Potential impact (for example, unauthorized data exposure, CSRF bypass, XXE, or secret leakage)
- Suggested remediation, if available

## Security Architecture Highlights

- **Authentication**: Argon2id password hashing, HttpOnly `SameSite=Lax` session cookies (`ck_session`), SHA-256 token hashing at rest, and double-submit CSRF validation (`ck_csrf`).
- **Authorization**: Organisation and facility RBAC (`owner`, `operator`, `buyer_reviewer`) with strict server-side enforcement and a 20-field buyer allowlist on all buyer-facing payloads, rollups, exports, and Carbon CFO responses.
- **Upload & XML safety**: 15 MiB upload cap, magic-byte validation, encrypted PDF rejection, bounded image rendering (`pypdfium2`), private UUID storage outside static web roots, and `defusedxml` parsing for TallyPrime XML.
- **Optional AI privacy**: Core functionality runs offline. When Google Gemini is explicitly configured and consented, sensitive patterns (keys, tax/bank/contact identifiers) are redacted prior to transmission and document text is framed as untrusted data.
- **PWA caching**: Workbox runtime caching excludes `/api/*` and private document/report routes (`NetworkOnly`).

## Out of Scope / Known Considerations

- Real-world production deployments require HTTPS custom domains on the same registrable site, managed PostgreSQL, persistent private disk storage, `COOKIE_SECURE=true`, and a strong `SESSION_SECRET`.
- Downloaded offline PDF/CSV/JSON copies cannot be remotely erased after a grant or Carbon Passport is revoked (future server access is blocked immediately).
- Please verify live dependency advisories via `npm audit` and Python package updates before deploying.
