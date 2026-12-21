"""Tests for Studio workflow, style_sheet_hash guard, preview 540x960, QA & strict_four_eyes."""

from __future__ import annotations

from uuid import UUID, uuid4

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def _seed_approvers(repo: InMemoryPlatformRepository, brand_id: UUID) -> tuple[UUID, UUID]:
    ed_app_id = uuid4()
    fin_app_id = uuid4()
    repo.upsert_user_profile(
        user_id=ed_app_id, full_name="Revisor Editorial", email="revisor@example.com"
    )
    repo.upsert_user_profile(
        user_id=fin_app_id, full_name="Aprovador Final", email="final@example.com"
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_id, user_id=ed_app_id, role="APROVADOR_EDITORIAL"
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_id, user_id=fin_app_id, role="APROVADOR_FINAL"
    )
    return ed_app_id, fin_app_id


def test_studio_multiformat_preview_lgpd_and_double_approval(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    ed_app, fin_app = _seed_approvers(repo, seeded["brand_a"])
    editor_h = {
        "Authorization": f"Bearer {make_jwt(seeded['editor'], aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    rev_h = {
        "Authorization": f"Bearer {make_jwt(ed_app, aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    fin_h = {
        "Authorization": f"Bearer {make_jwt(fin_app, aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    admin_h = {
        "Authorization": f"Bearer {make_jwt(seeded['admin_master'], aal='aal2')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }

    # Style sheet creation
    sheet = client.post(
        "/api/v1/studio/style-sheets",
        headers=editor_h,
        json={"name": "Visual Alpha 9:16"},
    )
    assert sheet.status_code == 201
    sheet_id = sheet.json()["id"]

    # Create REEL requiring LGPD voice/image consent
    item = client.post(
        "/api/v1/studio/items",
        headers=editor_h,
        json={
            "format": "REEL",
            "title": "Lançamento Verão",
            "script_body": "Roteiro completo com gancho forte nos 3 segundos iniciais.",
            "caption_body": "Confira o lançamento especial desta temporada!",
            "style_sheet_id": sheet_id,
            "requires_voice_or_image_consent": True,
        },
    )
    assert item.status_code == 201
    item_id = item.json()["id"]

    # Economy preview 540x960 allowed before Approval 1
    prev = client.post(
        f"/api/v1/studio/items/{item_id}/preview",
        headers=editor_h,
        json={},
    )
    assert prev.status_code == 201
    assert prev.json()["job_tier"] == "ECONOMY_540X960"

    # FINAL_PAID blocked before Approval 1
    early_final = client.post(
        f"/api/v1/studio/items/{item_id}/render-final",
        headers=editor_h,
        json={},
    )
    assert early_final.status_code == 400

    # Optimistic concurrency conflict (409)
    stale = client.patch(
        f"/api/v1/studio/items/{item_id}",
        headers=editor_h,
        json={"expected_version": 99, "title": "Conflito"},
    )
    assert stale.status_code == 409

    # Submit -> Editorial approval
    sub = client.post(
        f"/api/v1/studio/items/{item_id}/submit-editorial",
        headers=editor_h,
        json={"expected_version": 1},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "PENDING_EDITORIAL"

    app1 = client.post(
        f"/api/v1/studio/items/{item_id}/approve-editorial",
        headers=admin_h,
        json={"expected_version": sub.json()["version"]},
    )
    assert app1.status_code == 200
    assert app1.json()["status"] == "PENDING_FINAL"

    # strict_four_eyes: same ADMIN_MASTER cannot approve final
    same_user = client.post(
        f"/api/v1/studio/items/{item_id}/approve-final",
        headers=admin_h,
        json={"expected_version": app1.json()["version"]},
    )
    assert same_user.status_code == 403
    assert any(
        e["action"] == "content.strict_four_eyes_denied" for e in repo.list_audit_logs()
    )

    # Distinct final approver succeeds
    app2 = client.post(
        f"/api/v1/studio/items/{item_id}/approve-final",
        headers=fin_h,
        json={"expected_version": app1.json()["version"]},
    )
    assert app2.status_code == 200

    # FINAL_PAID blocked until active LGPD consent exists
    no_lgpd = client.post(
        f"/api/v1/studio/items/{item_id}/render-final",
        headers=editor_h,
        json={},
    )
    assert no_lgpd.status_code == 400

    # Record active LGPD consent -> FINAL_PAID succeeds
    repo.create_lgpd_consent(
        {
            "brand_profile_id": seeded["brand_a"],
            "consent_type": "IMAGE_AND_VOICE",
            "responsible_name": "Cliente Alpha",
            "terms_version": "v1.0",
        }
    )
    final_job = client.post(
        f"/api/v1/studio/items/{item_id}/render-final",
        headers=editor_h,
        json={},
    )
    assert final_job.status_code == 201
    assert final_job.json()["job_tier"] == "FINAL_PAID"

    # Also test CLIENTE_PORTAL is blocked from Studio & Agents
    client_h = {
        "Authorization": f"Bearer {make_jwt(seeded['client'], aal='aal1')}",
        "X-Brand-Profile-Id": str(seeded["brand_a"]),
    }
    assert (
        client.post(
            f"/api/v1/studio/items/{item_id}/agents/run",
            headers=client_h,
            json={"agent_code": "QA-02"},
        ).status_code
        == 403
    )

    # Internal QA agent works
    qa = client.post(
        f"/api/v1/studio/items/{item_id}/agents/run",
        headers=rev_h,
        json={"agent_code": "QA-02"},
    )
    assert qa.status_code == 201
    assert qa.json()["qa_passed"] is True

    # Changing style_sheet_id post-approval invalidates snapshot_hash & cancels FINAL_PAID job!
    sheet2 = client.post(
        "/api/v1/studio/style-sheets",
        headers=editor_h,
        json={"name": "Visual Alpha V2"},
    )
    sched = repo.create_schedule(
        {
            "brand_profile_id": seeded["brand_a"],
            "content_item_id": UUID(item_id),
            "status": "SCHEDULED",
        }
    )
    edited = client.patch(
        f"/api/v1/studio/items/{item_id}",
        headers=editor_h,
        json={
            "expected_version": app2.json()["version"],
            "style_sheet_id": sheet2.json()["id"],
        },
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "DRAFT"
    assert edited.json()["snapshot_hash"] is None
    assert repo.schedules[sched["id"]]["status"] == "PAUSED_ON_EDIT"
    jobs = repo.list_render_jobs_for_item(UUID(item_id))
    assert all(j["status"] == "CANCELLED" for j in jobs)
