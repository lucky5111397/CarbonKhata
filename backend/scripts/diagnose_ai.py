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

from app.config import get_settings  # noqa: E402


def main() -> int:
    settings = get_settings()
    try:
        from app.services import ai_provider
    except ImportError as exc:
        print(f"Error: ai_provider module unavailable: {exc}", file=sys.stderr)
        return 1

    print(
        f"Configured flags (no secrets printed): "
        f"amd_tokenlab={settings.is_amd_configured} (model={settings.amd_tokenlab_model}), "
        f"gemini={settings.is_gemini_configured} (model={settings.gemini_model})"
    )

    if hasattr(ai_provider, "diagnose_providers"):
        result = ai_provider.diagnose_providers()
    else:
        result = ai_provider.get_provider_status()

    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
