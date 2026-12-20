"""Tests for Platform Administration, alphanumeric CNPJ & Kill Switch."""

from __future__ import annotations

import time
from uuid import UUID

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def test_organization_alphanumeric_cnpj_and_brand_creation(
    client: TestClient,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["super_admin"], aal="aal2")
    headers = {"Authorization": f"Bearer {token}"}

    # Valid 2026 alphanumeric CNPJ
    ok = client.post(
        "/api/v1/admin/organizations",
        headers=headers,
        json={
            "legal_name": "Agência Nova SA",
            "cnpj": "ab12cd340001ef",
            "state_uf": "rj",
        },
    )
    assert ok.status_code == 201
    assert ok.json()["cnpj"] == "AB12CD340001EF"
    org_id = ok.json()["id"]

    # Invalid CNPJ rejected
    bad = client.post(
        "/api/v1/admin/organizations",
        headers=headers,
        json={"legal_name": "Invalida LTDA", "cnpj": "123"},
    )
    assert bad.status_code == 422

    brand = client.post(
        "/api/v1/admin/brands",
        headers=headers,
        json={
            "organization_id": org_id,
            "slug": "marca-gamma",
            "display_name": "Marca Gamma",
            "timezone": "America/Sao_Paulo",
        },
    )
    assert brand.status_code == 201
    assert brand.json()["slug"] == "marca-gamma"


def test_super_admin_last_active_protection(
    client: TestClient,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["super_admin"], aal="aal2")
    headers = {"Authorization": f"Bearer {token}"}

    # Cannot remove last active Super Admin
    blocked = client.delete(
        f"/api/v1/admin/super-admins/{seeded['super_admin']}",
        headers=headers,
    )
    assert blocked.status_code == 400

    # Promote a second one, then revoke succeeds
    promo = client.post(
        "/api/v1/admin/super-admins",
        headers=headers,
        json={"user_id": str(seeded["editor"])},
    )
    assert promo.status_code == 201

    rev = client.delete(
        f"/api/v1/admin/super-admins/{seeded['editor']}",
        headers=headers,
    )
    assert rev.status_code == 200


def test_kill_switch_revokes_existing_sessions_immediately(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    past_iat = int(time.time()) - 10
    editor_token = make_jwt(seeded["editor"], aal="aal1", iat=past_iat)
    admin_token = make_jwt(seeded["super_admin"], aal="aal2", iat=int(time.time()))

    before = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {editor_token}"},
    )
    assert before.status_code == 200

    kill = client.post(
        "/api/v1/admin/sessions/kill-switch",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "scope": "USER",
            "target_user_id": str(seeded["editor"]),
            "reason": "Encerramento preventivo de sessão",
        },
    )
    assert kill.status_code == 200
    assert kill.json()["revoked"] is True

    after = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {editor_token}"},
    )
    assert after.status_code == 401
    assert any(entry["action"] == "sessions.kill_switch" for entry in repo.list_audit_logs())
