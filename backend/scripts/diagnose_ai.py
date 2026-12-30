"""Manual AI provider diagnostic CLI.

Usage (run explicitly from backend/):
    venv\\Scripts\\python.exe scripts\\diagnose_ai.py

Never runs automatically on startup. Never prints API keys, headers, or secret values.
Calls app.services.ai_provider.diagnose_providers() to perform a bounded connectivity
check against configured providers (AMD Token Lab primary, Gemini fallback).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ai_provider import diagnose_providers  # noqa: E402


def main() -> int:
    outcomes = diagnose_providers()["results"]
    safe_fields = ("configured", "ok", "http_status", "error_code", "refused", "key_format_mismatch")
    print(json.dumps({
        provider: {field: result.get(field) for field in safe_fields}
        for provider, result in outcomes.items()
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
