"""Tests for strict X-Brand-Profile-Id isolation & role boundaries."""

from __future__ import annotations

from uuid import UUID

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def test_missing_brand_header_rejected(
    client: TestClient,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["editor"], aal="aal1")
    resp = client.get(
        "/api/v1/brands/current",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400


def test_cross_brand_header_and_resource_mismatch_blocked_and_audited(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["editor"], aal="aal1")

    # Wrong header brand (editor belongs only to Brand A)
    bad_header = client.get(
        "/api/v1/brands/current",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Brand-Profile-Id": str(seeded["brand_b"]),
        },
    )
    assert bad_header.status_code == 403

    # Right header brand, mismatched target resource brand
    mismatch = client.get(
        f"/api/v1/brands/{seeded['brand_b']}/context",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Brand-Profile-Id": str(seeded["brand_a"]),
        },
    )
    assert mismatch.status_code == 403

    denied_logs = [
        entry
        for entry in repo.list_audit_logs()
        if entry["action"] == "brand.cross_brand_denied" and entry["http_status"] == 403
    ]
    assert len(denied_logs) >= 2


def test_brand_switch_is_audited(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["editor"], aal="aal1")
    resp = client.post(
        "/api/v1/auth/brand-switch",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Brand-Profile-Id": str(seeded["brand_a"]),
        },
        json={"target_brand_profile_id": str(seeded["brand_a"])},
    )
    assert resp.status_code == 200
    assert any(entry["action"] == "brand.switched" for entry in repo.list_audit_logs())


def test_client_portal_cannot_access_platform_admin(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["client"], aal="aal2")
    resp = client.get(
        "/api/v1/admin/organizations",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert any(
        entry["action"] == "platform_admin.denied" and entry["http_status"] == 403
        for entry in repo.list_audit_logs()
    )
