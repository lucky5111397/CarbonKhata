# Contributing to CarbonKhata

Thank you for your interest in improving **CarbonKhata**. Contributions—bug reports, documentation improvements, emission factor source updates, localization refinements, and code changes—are welcome.

## Development Principles

- **Data honesty first**: Never fabricate missing bill quantities, dates, savings, confidence scores, or emission factors. Preserve `null` (unknown) as distinct from explicit `0`.
- **Calculation authority in Python**: Keep authoritative emissions, optimization, financing, and allowlist filtering in backend Python `Decimal` services rather than frontend floating-point fallbacks.
- **Privacy & least privilege**: Respect RBAC (`owner`, `operator`, `buyer_reviewer`), the 20-field buyer allowlist, private upload boundaries, and secret-free logging.
- **No external API dependency for core flows**: Core accounting, planning, financing, Carbon CFO, and QR passports must continue working with `GEMINI_API_KEY` empty.
- **Minimal, targeted changes**: Follow existing patterns and avoid introducing unnecessary dependencies.

## Local Setup

1. Fork the repository and clone your fork.
2. Follow [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) to install backend and frontend dependencies and configure local `.env` files.
3. Run database migrations against a disposable SQLite database and optionally seed the isolated **Kanpur Metal Works** sample workspace.

## Branch & Pull Request Workflow

1. Create a descriptive branch from `main` (for example, `fix/ledger-csv-rounding` or `docs/factor-provenance`).
2. Keep pull requests focused on a single concern.
3. Add or update automated tests for behavioral changes and bug fixes.
4. Update both `frontend/src/locales/en.json` and `frontend/src/locales/hi.json` when adding or changing user-facing text.
5. Run the relevant checks documented in [docs/TESTING.md](docs/TESTING.md) before opening your pull request:
   - Backend: `pytest tests -q --tb=short` (with isolated test DB and blank `GEMINI_API_KEY`)
   - Migrations: `alembic upgrade head` on a disposable database
   - Frontend: `npm run lint`, `npx tsc -p tsconfig.app.json --noEmit`, `npx tsc -p tsconfig.node.json --noEmit`, and `npm run build`
6. Confirm no secrets, `.env` files, local databases, backups, or private uploaded documents are included in your diff.

## Issue Reporting

Use the provided GitHub issue templates for bug reports and feature requests. Never attach real customer invoices, personal data, session cookies, database dumps, or API keys to public issues.

## License

By contributing to CarbonKhata, you agree that your contributions will be licensed under the repository's MIT License ([LICENSE](LICENSE)). Existing upstream attribution in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) must remain intact.
