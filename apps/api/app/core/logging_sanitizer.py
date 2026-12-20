"""Log sanitization & safe access-log middleware.

Guarantees tokens, query parameters (`?token=...`), authorization headers, and
credentials are never written in cleartext to HTTP logs or audit metadata.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("gadap.access")

REDACTED = "[REDACTED]"

SENSITIVE_QUERY_KEYS = frozenset(
    {
        "token",
        "access_token",
        "refresh_token",
        "code",
        "secret",
        "password",
        "apikey",
        "api_key",
    }
)

SENSITIVE_KEY_PARTS = (
    "token",
    "secret",
    "password",
    "authorization",
    "api_key",
    "apikey",
    "cookie",
    "credential",
)

ALLOWED_TOKEN_META_KEYS = frozenset({"token_hash", "token_id", "invite_token_id"})

BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]+=*")
QUERY_TOKEN_RE = re.compile(
    r"(?i)([?&#](?:token|access_token|refresh_token|code|secret|password|apikey|api_key)=)[^&\s#]+"
)


def redact_query_string(url_or_query: str) -> str:
    """Redact sensitive query/fragment parameters from a URL or raw query string."""
    if not url_or_query:
        return url_or_query

    parts = urlsplit(url_or_query)
    if parts.query:
        redacted_pairs = [
            (k, REDACTED if k.lower() in SENSITIVE_QUERY_KEYS else v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
        ]
        new_query = urlencode(redacted_pairs)
    else:
        new_query = ""

    new_fragment = QUERY_TOKEN_RE.sub(rf"\1{REDACTED}", parts.fragment) if parts.fragment else ""
    result = urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, new_fragment))
    return QUERY_TOKEN_RE.sub(rf"\1{REDACTED}", result)


def _sanitize_value(key: str, value: Any) -> Any:
    lower_key = key.lower()
    if (
        lower_key not in ALLOWED_TOKEN_META_KEYS
        and any(part in lower_key for part in SENSITIVE_KEY_PARTS)
    ):
        return REDACTED

    if isinstance(value, dict):
        return {str(k): _sanitize_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(key, item) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_value(key, item) for item in value]
    if isinstance(value, str):
        sanitized = BEARER_RE.sub(f"Bearer {REDACTED}", value)
        sanitized = QUERY_TOKEN_RE.sub(rf"\1{REDACTED}", sanitized)
        return sanitized
    return value


def sanitize_metadata(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively sanitize dictionaries before storing in audit_logs or logs."""
    return {str(k): _sanitize_value(str(k), v) for k, v in data.items()}


class SafeAccessLogMiddleware(BaseHTTPMiddleware):
    """Logs HTTP method, sanitized path, and status code without query secrets."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        raw_url = str(request.url.path)
        if request.url.query:
            raw_url = f"{raw_url}?{request.url.query}"
        safe_url = redact_query_string(raw_url)
        logger.info("%s %s -> %d", request.method, safe_url, response.status_code)
        return response
