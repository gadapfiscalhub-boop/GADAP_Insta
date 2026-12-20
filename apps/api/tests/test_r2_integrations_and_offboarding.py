"""Tests for R2 presigned URLs, read-only Drive/OneDrive vault & clean offboarding."""

from __future__ import annotations

import time
from uuid import UUID

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def test_r2_presigned_urls_ttl_and_cross_brand_block(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    headers = {
        "Authorization": f"Bearer {make_jwt(seeded['editor'], aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }

    # Valid upload presign
    up = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/uploads/presign",
        headers=headers,
        json={
            "filename": "../video final.mp4",
            "content_type": "video/mp4",
            "retention_class": "PREVIEW_30D",
            "ttl_seconds": 600,
        },
    )
    assert up.status_code == 200
    body = up.json()
    assert body["r2_key"].startswith(f"brands/{seeded['brand_a']}/preview_30d/")
    assert ".." not in body["r2_key"]
    assert body["retention_days"] == 30

    # Invalid TTL rejected (<300 or >900)
    bad_ttl = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/uploads/presign",
        headers=headers,
        json={
            "filename": "a.png",
            "retention_class": "PREVIEW_30D",
            "ttl_seconds": 3600,
        },
    )
    assert bad_ttl.status_code == 422

    # Cross-brand download key blocked and audited
    cross_key = f"brands/{seeded['brand_b']}/preview_30d/abc/secret.mp4"
    denied = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/uploads/presign-download",
        headers=headers,
        json={"r2_key": cross_key, "ttl_seconds": 600},
    )
    assert denied.status_code == 403
    assert any(entry["action"] == "r2.cross_brand_key_denied" for entry in repo.list_audit_logs())


def test_drive_onedrive_read_only_vault_and_revocation(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    admin_headers = {
        "Authorization": f"Bearer {make_jwt(seeded['admin_master'], aal='aal2')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }

    # Drive cannot request PUBLISH mode
    bad_mode = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/integrations",
        headers=admin_headers,
        json={
            "provider": "GOOGLE_DRIVE",
            "access_mode": "PUBLISH",
            "scoped_folder_id": "folder-123",
        },
    )
    assert bad_mode.status_code == 422

    # Drive requires scoped_folder_id
    missing_folder = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/integrations",
        headers=admin_headers,
        json={"provider": "ONEDRIVE", "access_mode": "READ_ONLY"},
    )
    assert missing_folder.status_code == 422

    synthetic_oauth = "oauth-val-" + "9988"
    saved = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/integrations",
        headers=admin_headers,
        json={
            "provider": "GOOGLE_DRIVE",
            "access_mode": "READ_ONLY",
            "scoped_folder_id": "drive-folder-alpha",
            "oauth_token": synthetic_oauth,
        },
    )
    assert saved.status_code == 201
    assert saved.json()["has_vault_token"] is True
    assert synthetic_oauth not in saved.text
    for entry in repo.list_audit_logs():
        assert synthetic_oauth not in str(entry)

    revoked = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/integrations/GOOGLE_DRIVE/revoke",
        headers=admin_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "REVOKED"
    assert revoked.json()["has_vault_token"] is False


def test_clean_offboarding_cancels_work_revokes_sessions_preserves_history(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    # Seed future schedule, active render job, integration and closed billing period
    repo.create_schedule({"brand_profile_id": seeded["brand_a"], "status": "SCHEDULED"})
    repo.create_render_job({"brand_profile_id": seeded["brand_a"], "status": "RUNNING"})
    repo.create_billing_period(
        {
            "brand_profile_id": seeded["brand_a"],
            "billing_month": "2026-10-01",
            "status": "CONSOLIDATED",
            "total_client_price_cents": 200000,
        }
    )

    admin_tok = make_jwt(seeded["admin_master"], aal="aal2", iat=int(time.time()))
    admin_headers = {
        "Authorization": f"Bearer {admin_tok}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    editor_old_token = make_jwt(seeded["editor"], aal="aal1", iat=int(time.time()) - 10)

    # Configure Meta integration
    client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/integrations",
        headers=admin_headers,
        json={
            "provider": "META_GRAPH",
            "access_mode": "PUBLISH",
            "oauth_token": "meta-tok-abc",
        },
    )

    off = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/offboard",
        headers=admin_headers,
        json={"reason": "Encerramento contratual solicitado pelo cliente"},
    )
    assert off.status_code == 200
    data = off.json()
    assert data["status"] == "OFFBOARDED"
    assert data["cancelled_schedules"] == 1
    assert data["cancelled_jobs"] == 1
    assert data["revoked_integrations"] == 1
    assert data["preserved_audit_logs"] is True
    assert data["preserved_consolidated_billing"] is True

    # Editor token issued before offboarding is now rejected with 401
    after = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {editor_old_token}"},
    )
    assert after.status_code == 401

    # Consolidated billing & audit logs remain intact
    assert len(repo.list_billing_periods(seeded["brand_a"])) == 1
    assert any(entry["action"] == "brand.offboarded" for entry in repo.list_audit_logs())
