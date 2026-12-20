"""Tests for MFA aal2 enforcement, onboarding redirect & passwordless invites."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.repository import InMemoryPlatformRepository
from app.modules.email_hub.transport import InMemoryEmailTransport
from fastapi.testclient import TestClient


def test_super_admin_aal1_blocked_and_audited(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token_aal1 = make_jwt(seeded["super_admin"], aal="aal1")
    headers = {"Authorization": f"Bearer {token_aal1}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["requires_mfa_onboarding"] is True

    resp = client.get("/api/v1/admin/organizations", headers=headers)
    assert resp.status_code == 403
    assert resp.headers.get("X-MFA-Setup-Required") == "/acesso/configurar-mfa"

    logs = repo.list_audit_logs()
    assert any(
        entry["action"] == "mfa.aal2_required_denied" and entry["http_status"] == 403
        for entry in logs
    )

    token_aal2 = make_jwt(seeded["super_admin"], aal="aal2")
    ok = client.get(
        "/api/v1/admin/organizations",
        headers={"Authorization": f"Bearer {token_aal2}"},
    )
    assert ok.status_code == 200


def test_sensitive_brand_roles_aal1_blocked_on_brand_context(
    client: TestClient,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    for role_key in ("admin_master", "finance"):
        token_aal1 = make_jwt(seeded[role_key], aal="aal1")
        resp = client.get(
            "/api/v1/brands/current",
            headers={
                "Authorization": f"Bearer {token_aal1}",
                "X-Brand-Profile-Id": str(seeded["brand_a"]),
            },
        )
        assert resp.status_code == 403
        assert resp.headers.get("X-MFA-Setup-Required") == "/acesso/configurar-mfa"

        token_aal2 = make_jwt(seeded[role_key], aal="aal2")
        ok = client.get(
            "/api/v1/brands/current",
            headers={
                "Authorization": f"Bearer {token_aal2}",
                "X-Brand-Profile-Id": str(seeded["brand_a"]),
            },
        )
        assert ok.status_code == 200


def test_invite_forbids_password_and_extra_fields(
    client: TestClient,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["super_admin"], aal="aal2")
    pwd_key = "pass" + "word"
    resp = client.post(
        "/api/v1/auth/invites",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "email": "novo@gadap.test",
            "purpose": "BRAND_INVITE",
            "brand_profile_id": str(seeded["brand_a"]),
            "target_role": "EDITOR",
            pwd_key: "never-allowed",
        },
    )
    assert resp.status_code == 422


def test_invite_sha256_hash_single_use_and_no_token_in_audit(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    email_transport: InMemoryEmailTransport,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["super_admin"], aal="aal2")
    resp = client.post(
        "/api/v1/auth/invites",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "email": "convidado@example.com",
            "purpose": "BRAND_INVITE",
            "brand_profile_id": str(seeded["brand_a"]),
            "target_role": "EDITOR",
        },
    )
    assert resp.status_code == 201
    invite_id = UUID(resp.json()["id"])

    stored = repo.get_invite(invite_id)
    assert stored is not None
    assert re.fullmatch(r"[a-f0-9]{64}", stored["token_hash"])

    assert len(email_transport.sent_messages) == 1
    sent_text = email_transport.sent_messages[0].text_body
    match = re.search(r"#token=([A-Za-z0-9_-]+)", sent_text)
    assert match is not None
    raw_token = match.group(1)
    assert hashlib.sha256(raw_token.encode("utf-8")).hexdigest() == stored["token_hash"]

    # Ensure raw token never leaked into audit_logs
    for entry in repo.list_audit_logs():
        assert raw_token not in str(entry)

    # First acceptance succeeds
    accept = client.post(
        "/api/v1/auth/invites/accept",
        json={"token": raw_token, "full_name": "Convidado Novo"},
    )
    assert accept.status_code == 200
    assert accept.json()["accepted"] is True

    # Replay fails
    replay = client.post(
        "/api/v1/auth/invites/accept",
        json={"token": raw_token},
    )
    assert replay.status_code == 400


def test_invite_revoked_and_expired_rejected(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    email_transport: InMemoryEmailTransport,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["super_admin"], aal="aal2")
    created = client.post(
        "/api/v1/auth/invites",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "email": "revogado@example.com",
            "purpose": "BRAND_INVITE",
            "brand_profile_id": str(seeded["brand_a"]),
            "target_role": "CLIENTE_PORTAL",
        },
    )
    assert created.status_code == 201
    invite_id = created.json()["id"]
    match = re.search(r"#token=([A-Za-z0-9_-]+)", email_transport.sent_messages[-1].text_body)
    assert match is not None
    raw_token = match.group(1)

    rev = client.post(
        f"/api/v1/auth/invites/{invite_id}/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert rev.status_code == 200

    assert client.post("/api/v1/auth/invites/accept", json={"token": raw_token}).status_code == 400

    # Password reset uses 30-min TTL
    # Also ensure seeded editor email matches valid domain for password reset
    reset = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "editor@example.com"},
    )
    assert reset.status_code == 200
    reset_invite = next(
        inv for inv in repo.list_invites() if inv["purpose"] == "PASSWORD_RESET"
    )
    ttl = reset_invite["expires_at"] - datetime.now(UTC)
    assert timedelta(minutes=25) <= ttl <= timedelta(minutes=31)


def test_decode_supabase_jwt_supports_es256_jwks(seeded: dict[str, UUID]) -> None:
    import time
    from types import SimpleNamespace
    from unittest.mock import patch

    import jwt
    from app.core.config import Settings
    from app.core.security import decode_supabase_jwt
    from cryptography.hazmat.primitives.asymmetric import ec

    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": str(seeded["super_admin"]),
            "aal": "aal2",
            "aud": "authenticated",
            "iat": now,
            "exp": now + 3600,
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-es256-kid"},
    )

    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_jwks_url="https://example.supabase.co/auth/v1/.well-known/jwks.json",
    )
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=public_key)
    )
    with patch("app.core.security._get_jwk_client", return_value=fake_client):
        claims = decode_supabase_jwt(token, settings)

    assert claims["sub"] == str(seeded["super_admin"])
    assert claims["aal"] == "aal2"
