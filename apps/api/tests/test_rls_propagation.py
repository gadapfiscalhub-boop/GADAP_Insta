"""Tests for PostgreSQL RLS JWT claim propagation and log sanitization."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from app.core.db import set_rls_jwt_context
from app.core.logging_sanitizer import REDACTED, redact_query_string, sanitize_metadata


def test_set_rls_jwt_context_propagates_sub_and_aal() -> None:
    cur = MagicMock()
    set_rls_jwt_context(
        cur,
        user_id="11111111-1111-1111-1111-111111111111",
        aal="aal2",
        role="authenticated",
    )
    calls = cur.execute.call_args_list
    assert calls[0].args[0] == "SET LOCAL ROLE authenticated;"
    assert "request.jwt.claims" in calls[1].args[0]
    claims = json.loads(calls[1].args[1][0])
    assert claims["sub"] == "11111111-1111-1111-1111-111111111111"
    assert claims["aal"] == "aal2"
    assert claims["role"] == "authenticated"


def test_redaction_strips_tokens_and_secrets() -> None:
    raw_url = "https://app.gadap.test/acesso/convite?token=secret123&next=/home#access_token=abc"
    safe = redact_query_string(raw_url)
    assert "secret123" not in safe
    assert "abc" not in safe
    assert REDACTED in safe

    cleaned = sanitize_metadata(
        {
            "invite_token": "raw-value",
            "token_hash": "a" * 64,
            "nested": {"authorization": "Bearer xyz123"},
        }
    )
    assert cleaned["invite_token"] == REDACTED
    assert cleaned["token_hash"] == "a" * 64
    assert cleaned["nested"]["authorization"] == REDACTED
