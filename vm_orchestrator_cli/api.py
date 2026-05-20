from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib import error, request


@dataclass(slots=True)
class ApiResponse:
    status_code: int
    body: Any


class ApiError(RuntimeError):
    pass


def api_request(base_url: str, method: str, path: str, payload: dict[str, Any] | None = None) -> ApiResponse:
    data = None
    headers = {"Accept": "application/json"}

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(
        url=f"{base_url.rstrip('/')}{path}",
        method=method,
        data=data,
        headers=headers,
    )

    try:
        with request.urlopen(req, timeout=30) as response:
            raw = response.read().decode("utf-8")
            body = _parse_response_body(raw)
            return ApiResponse(status_code=response.status, body=body)
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        body = _parse_response_body(raw, fallback={"detail": exc.reason})
        raise ApiError(f"HTTP {exc.code}: {json.dumps(body, ensure_ascii=False, indent=2)}") from exc
    except error.URLError as exc:
        raise ApiError(f"Could not reach backend: {exc.reason}") from exc


def _parse_response_body(raw: str, fallback: dict[str, Any] | None = None) -> Any:
    if not raw:
        return fallback or {}

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback or {"detail": raw}
