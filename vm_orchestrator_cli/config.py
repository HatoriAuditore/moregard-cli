from __future__ import annotations

import os


DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_OUTPUT_DIR = "generated-requests"


def resolve_base_url(cli_value: str | None) -> str:
    return cli_value or os.getenv("VM_ORCH_API_BASE_URL") or DEFAULT_BASE_URL
