"""Tests for presets, strict_four_eyes, pricing, atomic Budget Cap & LGPD."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def test_presets_and_brand_settings_aal2_and_timezone(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    editor_headers = {"Authorization": f"Bearer {make_jwt(seeded['editor'], aal='aal1')}"}
    presets = client.get("/api/v1/clients-brands/presets", headers=editor_headers)
    assert presets.status_code == 200
    assert len(presets.json()) >= 5

    # ADMIN_MASTER at aal1 blocked on settings update
    admin_aal1 = {
        "Authorization": f"Bearer {make_jwt(seeded['admin_master'], aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    blocked = client.patch(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}",
        headers=admin_aal1,
        json={"strict_four_eyes": False},
    )
    assert blocked.status_code == 403
    assert any(
        entry["action"] == "mfa.aal2_required_denied" for entry in repo.list_audit_logs()
    )

    # ADMIN_MASTER at aal2 succeeds & invalid timezone rejected
    admin_aal2 = {
        "Authorization": f"Bearer {make_jwt(seeded['admin_master'], aal='aal2')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    bad_tz = client.patch(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}",
        headers=admin_aal2,
        json={"timezone": "Mars/Olympus_Mons"},
    )
    assert bad_tz.status_code == 422

    ok = client.patch(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}",
        headers=admin_aal2,
        json={"strict_four_eyes": False, "timezone": "America/Manaus", "monthly_render_cap": 5},
    )
    assert ok.status_code == 200
    assert ok.json()["strict_four_eyes"] is False
    assert ok.json()["timezone"] == "America/Manaus"


def test_pricing_rules_require_aal2_and_finance_or_admin(
    client: TestClient,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    editor_headers = {
        "Authorization": f"Bearer {make_jwt(seeded['editor'], aal='aal2')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    denied = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/pricing-rules",
        headers=editor_headers,
        json={"format": "REEL", "unit_price_cents": 45000, "effective_from": "2026-12-01"},
    )
    assert denied.status_code == 403

    finance_headers = {
        "Authorization": f"Bearer {make_jwt(seeded['finance'], aal='aal2')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    created = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/pricing-rules",
        headers=finance_headers,
        json={"format": "REEL", "unit_price_cents": 45000, "effective_from": "2026-12-01"},
    )
    assert created.status_code == 201
    assert created.json()["unit_price_cents"] == 45000


def test_budget_cap_atomic_concurrency_alerts_and_utc_month_boundary(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    repo.update_brand(
        seeded["brand_a"],
        {"monthly_render_cap": 5, "timezone": "America/Sao_Paulo"},
    )

    # Golden Rule #7: 2026-12-01 01:30 UTC is still 2026-11-30 22:30 in Sao Paulo -> November!
    boundary_utc = datetime(2026, 12, 1, 1, 30, tzinfo=UTC)
    first = repo.consume_budget_cap_atomic(
        brand_profile_id=seeded["brand_a"],
        kind="PAID_RENDER",
        event_utc=boundary_utc,
    )
    assert first["allowed"] is True
    assert first["usage_month"] == "2026-11-01"

    # Concurrent lock test on December UTC noon: cap is 5, launch 10 parallel consumers
    dec_utc = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)

    def _consume(_: int) -> bool:
        res = repo.consume_budget_cap_atomic(
            brand_profile_id=seeded["brand_a"],
            kind="PAID_RENDER",
            event_utc=dec_utc,
        )
        return bool(res["allowed"])

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(_consume, range(10)))

    assert sum(1 for r in results if r) == 5
    usage = repo.get_monthly_usage(seeded["brand_a"], "2026-12-01")
    assert usage["paid_renders_count"] == 5
    assert usage["alerted_80_at"] is not None
    assert usage["alerted_100_at"] is not None

    # API consumption creates internal notification with client_visible == False
    repo.update_brand(seeded["brand_a"], {"monthly_revision_cap": 5})
    headers = {
        "Authorization": f"Bearer {make_jwt(seeded['editor'], aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    for _ in range(4):
        resp = client.post(
            f"/api/v1/clients-brands/brands/{seeded['brand_a']}/budget-cap/consume",
            headers=headers,
            json={"kind": "REVISION", "event_utc": "2026-10-15T12:00:00Z"},
        )
        assert resp.status_code == 200
    notes = repo.list_notifications(seeded["brand_a"])
    assert any(n["client_visible"] is False and "80%" in n["title"] for n in notes)
    assert repo.list_notifications(seeded["brand_a"], client_only=True) == []


def test_lgpd_consent_export_and_anonymize_preserves_audit_and_billing(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    repo.create_billing_period(
        {
            "brand_profile_id": seeded["brand_a"],
            "billing_month": "2026-11-01",
            "status": "CONSOLIDATED",
            "total_client_price_cents": 150000,
        }
    )

    admin_headers = {
        "Authorization": f"Bearer {make_jwt(seeded['admin_master'], aal='aal2')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    consent = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/lgpd/consents",
        headers=admin_headers,
        json={
            "consent_type": "IMAGE_AND_VOICE",
            "responsible_name": "Responsável Legal",
            "terms_version": "v1.0",
        },
    )
    assert consent.status_code == 201
    assert consent.json()["ip_address"]

    exported = client.get(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/lgpd/export/{seeded['editor']}",
        headers=admin_headers,
    )
    assert exported.status_code == 200
    assert exported.json()["subject"]["email"] == "editor@example.com"

    anon = client.post(
        f"/api/v1/clients-brands/brands/{seeded['brand_a']}/lgpd/anonymize/{seeded['editor']}",
        headers=admin_headers,
    )
    assert anon.status_code == 200
    assert anon.json()["status"] == "ANONYMIZED"

    # PII scrubbed, billing & audit preserved
    updated_user = repo.get_user_profile(seeded["editor"])
    assert updated_user is not None
    assert updated_user["full_name"] == "Usuário Anonimizado"
    assert len(repo.list_billing_periods(seeded["brand_a"])) == 1
    assert any(entry["action"] == "lgpd.pii_anonymized" for entry in repo.list_audit_logs())
