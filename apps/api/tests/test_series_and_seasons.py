"""Tests for Seasons, Episodes, optimistic 409, recap/cliffhanger & next-episode alerts."""

from __future__ import annotations

from uuid import UUID, uuid4

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def test_series_bible_cliffhanger_alert_and_recap_gate(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    ed_app = uuid4()
    fin_app = uuid4()
    repo.upsert_user_profile(user_id=ed_app, full_name="Rev", email="rev-ser@example.com")
    repo.upsert_user_profile(user_id=fin_app, full_name="Fin", email="fin-ser@example.com")
    repo.upsert_brand_membership(
        brand_profile_id=seeded["brand_a"], user_id=ed_app, role="APROVADOR_EDITORIAL"
    )
    repo.upsert_brand_membership(
        brand_profile_id=seeded["brand_a"], user_id=fin_app, role="APROVADOR_FINAL"
    )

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

    season = client.post(
        "/api/v1/series/seasons",
        headers=editor_h,
        json={
            "title": "Temporada Bastidores",
            "season_number": 1,
            "bible_markdown": "Tom direto, iluminação quente.",
            "anchored_visual_refs": [{"label": "Paleta Principal", "ref": "r2://ref1"}],
        },
    )
    assert season.status_code == 201
    season_id = season.json()["id"]

    ep1 = client.post(
        f"/api/v1/series/seasons/{season_id}/episodes",
        headers=editor_h,
        json={
            "episode_number": 1,
            "title": "Episódio 1",
            "cliffhanger_text": "Gancho inicial",
        },
    )
    ep2 = client.post(
        f"/api/v1/series/seasons/{season_id}/episodes",
        headers=editor_h,
        json={"episode_number": 2, "title": "Episódio 2"},
    )
    assert ep1.status_code == 201 and ep2.status_code == 201

    # Optimistic conflict on episode update
    conflict = client.patch(
        f"/api/v1/series/episodes/{ep1.json()['id']}",
        headers=editor_h,
        json={"expected_version": 9, "title": "Stale"},
    )
    assert conflict.status_code == 409

    # Updating Ep1 cliffhanger triggers controlled alert on Ep2 (client_visible = False)
    upd = client.patch(
        f"/api/v1/series/episodes/{ep1.json()['id']}",
        headers=editor_h,
        json={
            "expected_version": 1,
            "cliffhanger_text": "Novo gancho surpreendente!",
        },
    )
    assert upd.status_code == 200
    eps = client.get(f"/api/v1/series/seasons/{season_id}/episodes", headers=editor_h).json()
    ep2_after = next(e for e in eps if e["episode_number"] == 2)
    assert ep2_after["next_episode_alert_active"] is True
    assert repo.list_notifications(seeded["brand_a"], client_only=True) == []
    assert len(repo.list_notifications(seeded["brand_a"])) == 1

    # Content linked to Ep2 cannot pass final approval without recap_text
    item = client.post(
        "/api/v1/studio/items",
        headers=editor_h,
        json={
            "format": "REEL",
            "title": "Reel Ep 2",
            "script_body": "Roteiro completo do episódio dois.",
            "caption_body": "Legenda do episódio dois.",
            "season_id": season_id,
            "episode_id": ep2.json()["id"],
        },
    ).json()
    sub = client.post(
        f"/api/v1/studio/items/{item['id']}/submit-editorial",
        headers=editor_h,
        json={"expected_version": item["version"]},
    ).json()
    app1 = client.post(
        f"/api/v1/studio/items/{item['id']}/approve-editorial",
        headers=rev_h,
        json={"expected_version": sub["version"]},
    ).json()
    blocked_final = client.post(
        f"/api/v1/studio/items/{item['id']}/approve-final",
        headers=fin_h,
        json={"expected_version": app1["version"]},
    )
    assert blocked_final.status_code == 400

    # Fill recap -> final approval succeeds
    client.patch(
        f"/api/v1/series/episodes/{ep2.json()['id']}",
        headers=editor_h,
        json={
            "expected_version": ep2_after["version"],
            "recap_text": "No episódio anterior vimos o gancho surpreendente.",
        },
    )
    ok_final = client.post(
        f"/api/v1/studio/items/{item['id']}/approve-final",
        headers=fin_h,
        json={"expected_version": app1["version"]},
    )
    assert ok_final.status_code == 200

    plan = client.get(
        f"/api/v1/series/seasons/{season_id}/chained-schedule-plan",
        headers=editor_h,
    )
    assert plan.status_code == 200
    assert [row["episode_number"] for row in plan.json()] == [1, 2]
